"""NT1 bench parameters. Passive discovery, one approval per RAM change.

The user-facing endpoint accepts a named advertised value, never raw TX bytes.
CRC is only a serial line error check. The port and firmware must be trusted.
"""
import binascii
import re
import secrets
import time

KEY=re.compile('[A-Za-z][A-Za-z0-9_]{0,15}')
TOKEN=re.compile('[0-9A-F]{8}')
LIMIT=1000000
FRESH=3.0
APPROVAL=12.0
ACK=2.0

def packet(*parts):
    raw=','.join(['NT1',*map(str,parts)]).encode('ascii')
    return raw+('*%04X\n'%binascii.crc_hqx(raw,65535)).encode('ascii')

def number(text):
    if not re.fullmatch(r'0|-?[1-9][0-9]{0,6}',text) or abs(int(text))>LIMIT:
        raise ValueError('参数不是有效的定点整数')
    return int(text)

def fields(line):
    if len(line)>160:raise ValueError('NT1 行过长')
    raw,check=line.rstrip(b'\r\n').rsplit(b'*',1)
    if check!=('%04X'%binascii.crc_hqx(raw,65535)).encode('ascii'):raise ValueError('NT1 校验失败')
    items=raw.decode('ascii').split(',')
    if len(items)<6 or items[0]!='NT1' or not (KEY.fullmatch(items[2]) and TOKEN.fullmatch(items[3]) and KEY.fullmatch(items[4])):
        raise ValueError('NT1 标识无效')
    return items[1:]

class Channel:
    def __init__(self,clock=time.monotonic):
        self.clock=clock
        self.identity=secrets.token_hex(16)
        self.params={}
        self.intent=self.pending=self.undo=None
        self.status='等待设备主动声明 NT1 参数'
        self.blocked=False
        self.board=''
        self.bad=self.sent=0
        self.trail=[]
    def _event(self,label,key='',value=None,previous=None):
        self.status=label
        scale=self.params.get(key,{}).get('scale')
        self.trail.append(dict(label=label,key=key,value=value,previous=previous,scale=scale,ms=int(time.time()*1000)))
        self.trail=self.trail[-24:]
    def _uncertain(self):
        self.pending=self.intent=self.undo=None
        self.blocked=True
        self._event('本次写入结果未知，已锁定。先在板端核对当前值，再重新连接。')
    def _age(self):
        now=self.clock()
        if self.intent and (now>=self.intent['until'] or not self._fresh(self.params[self.intent['item']['key']])):
            self.intent=None
            self.status='确认已超时，未发送'
        if self.pending and now>=self.pending['until']:self._uncertain()
    def _fresh(self,item):
        return self.clock()-item['seen']<FRESH
    def receive(self,line):
        self._age()
        try:self._receive(fields(line))
        except (ValueError,TypeError,UnicodeError):self.bad+=1
    def _receive(self,parts):
        kind,board,nonce,key,*args=parts
        if kind=='READY':
            if len(args)!=5 or (key not in self.params and len(self.params)>=8):raise ValueError()
            lo,hi,step,scale,value=map(number,args)
            if not (lo<hi and 1<=step<=hi-lo and scale in (1,10,100,1000,10000) and
                    lo<=value<=hi and (value-lo)%step==0):raise ValueError()
            if self.board and self.board!=board:
                self._uncertain()
                return
            self.board=board
            item=dict(board=board,nonce=nonce,key=key,lo=lo,hi=hi,step=step,scale=scale,value=value)
            old=self.params.get(key)
            if self.intent and self.intent['item']['key']==key and self.intent['item']!=item:
                self.intent=None
                self.status='板端值或范围已变，请重新确认'
            self.params[key]=dict(item,seen=self.clock())
            if self.pending:
                p=self.pending
                if key==p['item']['key'] and p['ack'] and nonce!=p['item']['nonce']:
                    expected=dict(p['item'],nonce=nonce,value=p['value'])
                    if expected!=item:
                        self._uncertain()
                        return
                    self.undo=dict(key=key,value=p['item']['value'],item=item)
                    self.pending=None
                    self._event('已收到应答并回读一致',key,value)
            elif old is None and not self.blocked and not self.sent:self.status='已发现 NT1 参数 · 只读'
        elif kind=='ACK':
            if len(args)!=2:raise ValueError()
            ticket,value=args[0],number(args[1])
            p=self.pending
            if p and p['ticket']==ticket and (board,nonce,key)==tuple(p['item'][k] for k in ('board','nonce','key')):
                if value!=p['value']:self._uncertain()
                else:
                    p['ack']=True
                    self.status='已应答，等待独立回读'
            else:self.bad+=1
        else:raise ValueError()
    def snapshot(self):
        self._age()
        entries=[dict({k:v for k,v in item.items() if k!='seen'},fresh=self._fresh(item)) for item in self.params.values()]
        return dict(identity=self.identity,params=entries,status=self.status,pending=self.pending is not None,
                    armed=self.intent is not None,blocked=self.blocked,undo=self.undo,
                    bad=self.bad,sent=self.sent,trail=self.trail.copy())
    def _item(self,key):
        if not isinstance(key,str) or key not in self.params:raise ValueError('设备没有声明该参数')
        item=self.params[key]
        if not self._fresh(item):raise ValueError('板端声明已过期，未发送')
        return {k:v for k,v in item.items() if k!='seen'}
    def request(self,d,device):
        self._age()
        if d.get('identity')!=self.identity:raise ValueError('串口会话已变更')
        if d['op']=='cancel-param':
            if self.intent:self.status='已取消，未发送'
            self.intent=None
            return {}
        if self.blocked or self.pending:raise ValueError('等待板端回读或人工检查')
        if d['op']=='prepare-param':
            self.intent=None
            item=self._item(d.get('parameterName'))
            if d.get('isolated') is not True or d.get('board')!=item['board']:raise ValueError('请核对设备标识和台架状态')
            if d.get('nonce')!=item['nonce'] or d.get('previous')!=item['value']:raise ValueError('板端声明已有变化')
            value=d.get('value')
            if (type(value)!=int or not item['lo']<=value<=item['hi'] or
                    (value-item['lo'])%item['step'] or value==item['value']):
                raise ValueError('需要选择不同且符合步长与范围的值')
            token=secrets.token_hex(16)
            self.intent=dict(item=item,value=value,token=token,until=self.clock()+APPROVAL)
            self.status='待确认，尚未发送'
            return dict(token=token,item=item,value=value,validSeconds=int(APPROVAL))
        if d['op']!='commit-param':raise ValueError('未知调参请求')
        intent,self.intent=self.intent,None
        if not intent or intent['token']!=d.get('token') or d.get('confirm') is not True:
            raise ValueError('需要重新确认，未发送')
        item=intent['item']
        if self._item(item['key'])!=item:raise ValueError('板端声明已有变化，未发送')
        ticket=secrets.token_hex(4).upper()
        message=packet('SET',item['board'],item['nonce'],item['key'],ticket,item['value'],intent['value'])
        self.pending=dict(item=item,ticket=ticket,value=intent['value'],ack=False,until=self.clock()+ACK)
        self.sent+=1
        self._event('已发送一次，等待应答',item['key'],intent['value'],item['value'])
        try:
            if device.write(message)!=len(message):raise OSError()
        except Exception as exc:
            self._uncertain()
            raise ValueError(self.status) from exc
        return dict(sent=True)

class Bench:
    """Software device used only by the explicit simulator connection."""
    def __init__(self):
        self.value=500
        self.nonce='0000ABCD'
        self.ack=b''
    def announce(self):
        return packet('READY','SIM',self.nonce,'kp',0,2000,5,100,self.value)
    def read(self,n):
        if self.ack:
            result=self.ack
            self.ack=b''
            return result+self.announce()
        return self.announce() if not n%20 else b''
    def write(self,data):
        op,board,nonce,name,ticket,prev,nxt=fields(data)
        if (op,board,nonce,name)==('SET','SIM',self.nonce,'kp') and TOKEN.fullmatch(ticket) and number(prev)==self.value:
            value=number(nxt)
            if 0<=value<=2000 and value%5==0:
                self.value=value
                self.nonce='%08X'%((int(nonce,16)+1)&0xffffffff)
                self.ack=packet('ACK',board,nonce,name,ticket,value)
        return len(data)
