"""Local touch keyboard. Only a fixed character list ever goes to ICU."""
import subprocess

FIRST='王李张刘陈杨黄赵吴周徐孙马朱胡郭何高林罗郑梁谢宋唐许韩冯邓曹彭曾萧田董袁潘于蒋蔡余杜叶程苏魏吕丁任沈姚卢姜崔钟谭陆汪范金石廖贾夏韦付方白邹孟熊秦邱江尹薛闫段雷侯龙史陶黎贺顾毛郝龚邵万严赖武戴莫孔向汤钱施牛洪齐安常温康谭易关严尤乐区单欧阳'
GIVEN='小大明华宇子一轩浩然晨欣雨欣怡思嘉文杰志强国伟俊红晓静敏丽娜洋婷鹏军波芳涛勇秀英凯磊鑫慧峰超阳博琳飞成宁玉海龙建生平佳瑞凡青雪晴诗涵萱可馨琪爱梓萌悦星云璇依美安梦越瑶昊帆泽霖铭乐毅天佳豪恒辉宏达坤航欢笑诚亮林瑞新文元春光玥媛柳高山水东南西北果豆团宝贝虎龙米多朵'
ALIASES=('团团','圆圆','小宇','小熊猫','小明','小雨','小乐','悠悠','可可','小星')
INDEX={}
LIMIT=6

def build_index():
    chars=list(dict.fromkeys(FIRST+GIVEN+''.join(
        bytes((a,b)).decode('gb2312',errors='ignore')
        for a in range(176,248) for b in range(161,255))))
    try:
        codes=subprocess.check_output(['uconv','-x','Han-Latin;Latin-ASCII;Lower'],
            input='\n'.join(chars),encoding='utf8',timeout=12).splitlines()
        if len(chars)!=len(codes):return
    except (OSError,subprocess.SubprocessError):
        return
    special={'zeng':'曾','shan':'单','qu':'区','ou':'欧区','qiu':'邱仇',
             'yue':'月岳乐','jie':'杰洁解','lv':'吕绿','nv':'女','zhai':'翟','zhong':'钟仲重'}
    result={}
    for ch,py in zip(chars,codes):
        result[py]=result.get(py,'')+ch
    for py,top in special.items():
        result[py]=''.join(dict.fromkeys(top+result.get(py,'')))
    INDEX.update(result)

class Editor:
    def __init__(self,default):
        self.default=default
        self.save=False
        self.name=self.code=self.notice=''
        self.page=0
        self.mode='拼音' if INDEX else 'ABC'

    def choices(self):
        return INDEX.get(self.code,'') if self.code else ALIASES

    def keys(self):
        yield (5,4,74,45,'返回','back')
        yield (257,4,111,45,'长期保存','persist')
        yield (372,4,103,45,'入库','save')
        options=self.choices()
        for i,s in enumerate(options[self.page*5:self.page*5+5]):
            yield (5+i*80,55,76,44,s,'pick:'+s)
        if len(options)>5:
            yield (405,55,70,44,'换一组','more')
        rows=('QWERTYUIOP','ASDFGHJKL','ZXCVBNM') if self.mode!='123' else ('12345','67890')
        for i,row in enumerate(rows):
            width=48 if self.mode!='123' else 94
            start=(480-len(row)*width)//2
            for k,ch in enumerate(row):
                yield (start+width*k+2,104+52*i,width-4,48,ch,'type:'+ch)
        for i,key in enumerate(('拼音','ABC','123','退格','清空')):
            yield (4+95*i,262,92,53,key,key)

    def key_at(self,x,y):
        for a,b,w,h,label,key in self.keys():
            if a<=x<a+w and b<=y<b+h:return key
        return ''

    def apply(self,key):
        self.notice=''
        if key=='persist':
            self.save=not self.save
            return
        if key=='more':
            self.page=(self.page+1)%max(1,(len(self.choices())+4)//5)
            return
        self.page=0
        if key=='退格':
            if self.code:self.code=self.code[:-1]
            else:self.name=self.name[:-1]
        elif key=='清空':
            self.name=self.code=''
        elif key in ('拼音','ABC','123'):
            if key=='拼音' and not INDEX:
                self.notice='拼音尚未就绪'
                return
            self.mode=key
            self.code=''
        elif key.startswith(('type:','pick:')):
            s=key.split(':')[1]
            if len(self.name)>=LIMIT:self.notice='最多六个字'
            elif key.startswith('pick:'):
                self.name=(self.name+s) if self.code else s
                self.code=''
            elif self.mode=='拼音':self.code=(self.code+s.lower())[:6]
            else:self.name+=s

    def value(self):
        if self.code:
            self.notice='请先选择汉字'
            return None
        return self.name or self.default

class Roster:
    """Explicit touch-only management, no names drawn on the home page."""
    def __init__(self):
        self.page=0
        self.confirm=None
        self.notice=''
        self.ids=()

    def refresh(self,db):
        self.ids=tuple(reversed(db.entries))
        self.page=min(self.page,max(0,(len(self.ids)-1)//4))
        self.visible=self.ids[self.page*4:self.page*4+4]
        if self.confirm not in self.visible and self.confirm!='temp':self.confirm=None
