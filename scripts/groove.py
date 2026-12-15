"""Original 4/4 instrumental, stereo 48 kHz. All time ranges use output seconds.
Usage: python groove.py --bpm 115 --seconds 30 --chorus 16.7:29 --out take1
"""
import argparse, functools, math
from pathlib import Path
import numpy as np
import scipy.signal as sig
import soundfile as sf

ap=argparse.ArgumentParser()
ap.add_argument('--bpm',type=float,default=120,help='Quarter notes per minute (default: 120)')
ap.add_argument('--bars',type=int,default=36,help='Number of four-beat bars (default: 36)')
ap.add_argument('--seconds',type=float,help='Override length; the ending hit defaults to the last whole beat with at least .74 s of tail')
ap.add_argument('--end-hit',type=float)
ap.add_argument('--breaks',default='',help='Drop the band out in these time ranges: 12:12.5,25:26')
ap.add_argument('--chorus',default='',help='Dance sections in seconds, e.g. 16.7:28,38:50. Starts snap to the nearest bar.')
ap.add_argument('--verse-db',type=float,default=0,help='Lower the backing track outside --chorus by this many dB, e.g. -11. Default: 0.')
ap.add_argument('--out',default='.')
ap.add_argument('--seed',default=8831,type=int)
args=ap.parse_args()
S=48000; PI=math.pi; TAU=2*PI
if not math.isfinite(args.bpm) or args.bpm <= 0:
 ap.error("--bpm must be a positive finite number.")
BEAT=60/args.bpm
BAR=4*BEAT
STEP=BEAT/4
if not math.isfinite(BAR) or STEP*S < 1:
 ap.error("--bpm is outside the representable tempo range.")
D=args.seconds if args.seconds is not None else args.bars*BAR
if not math.isfinite(D) or D<6:
 ap.error("Use a duration of at least 6 seconds.")
H=args.end_hit if args.end_hit is not None else math.floor((D-.74)/BEAT)*BEAT
if args.end_hit is None and H<5:
 H=5.0
if not 5 <= H <= D-.1:
 ap.error("Place the ending accent from 5 s to duration - 0.1 s.")
def ranges(spec,flag):
 if not spec:return []
 result=[]
 for pair in spec.split(','):
  try:a,b=map(float,pair.split(':'))
  except ValueError:ap.error(f"{flag} expects start:end pairs separated by commas.")
  if not (0<=a<b and math.isfinite(b)):
   ap.error(f"{flag} needs finite times with 0 <= start < end.")
  result.append((a,b))
 return result
breaks=ranges(args.breaks,'--breaks')
BARS=math.ceil(D/BAR) if args.seconds is not None else args.bars
dance={}
windows=[]
if not math.isfinite(args.verse_db) or args.verse_db>0 or (args.verse_db and not args.chorus):
 ap.error("--verse-db requires --chorus and a finite gain of 0 dB or less.")
for a,b in ranges(args.chorus,'--chorus'):
 first=round(a/BAR)
 if first*BAR>=min(b,D) or a>=D:
  ap.error("No downbeat in --chorus after snapping its start to the nearest bar.")
 windows.append((first*BAR,min(b,D)))
 for bar_index in range(first,math.ceil(min(b,D)/BAR)):
  dance[bar_index]=(bar_index-first,b)
out=Path(args.out)
if any((out / fn).exists() for fn in ('score.wav', 'drums.wav', 'band.wav')):
 ap.error("Choose a new output directory. A score or stem already exists.")
out.mkdir(parents=True,exist_ok=True)
N=int(round(S*D))
rng=np.random.default_rng(args.seed)
rr=rng.uniform
def tvec(d):return np.arange(round(d*S))/S
def pitch(p):return 440*2**((p-69)/12)
def fil(x,cut,kind='lowpass',order=2):
 return sig.sosfilt(sig.butter(order,cut,fs=S,btype=kind,output='sos'),x)
def hp(x,f,order=2):return fil(x,f,'highpass',order)
def noise(t,f=None):
 x=rng.standard_normal(t.shape)
 if f is None:return x
 y=fil(x,f,'bandpass')
 return y/(np.std(y)+1e-8)
def phase(f):return TAU/S*np.cumsum(f)
def fade(t,at,dc):return (-np.expm1(-t/at))*np.exp(-t/dc)
def release(t,hold,dec):return np.exp(-np.maximum(0,t-hold)/dec)
def iconv(x,ir):return sig.oaconvolve(x,ir,mode='full')[:len(x)]
def gtramp(t,a):return (1-np.exp(-t/a))
# Signal paths. The shared bus gain below also scales each stem for a perfect re-sum.
drum,bass,keys,riffs=[np.zeros((N,2),np.float32) for _ in range(4)]
def put(dst,t,w,v,p=0,sw=0):
 if not w.size:return
 pos=round(S*(t+rr(-sw,sw))); i=max(pos,0);end=min(N,len(w)+pos)
 if i>=end:return
 x=w[i-pos:end-pos]*v
 angle=(p+1)*PI/4
 dst[i:end,0]+=x*np.cos(angle);dst[i:end,1]+=x*np.sin(angle)
def endstop(w,d=.006):
 n=min(len(w),int(d*S)); w[-n:]*=np.linspace(1,0,n)**2
 return w.astype('f')
@functools.lru_cache(None)
def kit(typ,i):
 v=rr(.976,1.026)
 if typ=='kick':
  t=tvec(.49); P=TAU*(51*v*t+2.16*(1-np.exp(-t/.022))+.9*(1-np.exp(-t/.0038)))
  x=(np.sin(P)+.14*np.sin(2*P+.2)+.05*np.sin(3*P+1.2))*fade(t,.0009,.128)*release(t,.23,.055)
  x+=.095*noise(t,[1350,4400])*fade(t,.00023,.004)+.16*np.sin(2*P+.9)*fade(t,.0003,.016)
  return endstop(np.tanh(x*1.85)*.86)
 if typ=='snare':
  t=tvec(.4); P=TAU*(184*v*t+.98*(1-np.exp(-t/.014)))
  a=(.66*np.sin(P)+.34*np.sin(1.72*P+.4)+.17*np.sin(P*2.42+2))*fade(t,.00044,.062)
  n=noise(t,[1400,11200])*.21+noise(t,[680,3800])*.21
  a+=n*fade(t,.00075,.082)+noise(t,[6200,14200])*.07*fade(t,.0003,.11)
  return endstop(np.tanh(a*1.44))
 if typ=='clap':
  t=tvec(.37);e=0.
  for off,val in [(.0001,.68),(.008,.52),(.014,.84),(.025,1.)]:
   z=t-off*rr(.85,1.2);e=e+val*np.where(z>0,np.exp(-z/.0055),0)
  x=noise(t,[900,2340])*.34+noise(t,[1900,8700])*.23
  return endstop(np.tanh(x*(e+.44*fade(t,.028,.09))))
 if typ in ['hh','open','pedal','crash','tamb','shaker']:
  dur,dc,atk={'hh':(.16,.023,.00042),'open':(.43,.117,.0007),'pedal':(.24,.047,.0018),'crash':(1.92,.53,.002),'tamb':(.33,.076,.0028),'shaker':(.12,.019,.009)}[typ]
  t=tvec(dur); r=noise(t,[6800,15300])
  if typ!='shaker':
   e=0
   for k in [3122,4723,5218,6480,7025,9177,11529]:
    e=e+np.sin(TAU*k*rr(.97,1.03)*t+rr(0,TAU)+1.25*np.sin(TAU*rr(90,315)*t))
   r=.66*r+.2*e+.24*noise(t,[4750,10070])
  if typ=='tamb':r=.77*r+.4*noise(t,[2800,7600]);r*=1+.23*np.cos(230*t)
  if typ=='crash':r=fil(r,13500)+.5*noise(t,[2200,5500]);r+=.3*noise(t,[600,3100])*np.exp(-t/.23)
  return endstop(r*fade(t,atk,dc*v))
 if typ=='rim':
  t=tvec(.19)
  return endstop((.68*np.sin(TAU*515*v*t)+.47*np.sin(TAU*820*v*t)+.2*np.sin(TAU*1602*t)+.2*noise(t,[1500,4250]))*fade(t,.0003,.025))
 if typ=='scratch':
  t=tvec(.09); x=noise(t,[700,5650])
  return endstop(x*fade(t,.002,.014)*(1+.41*np.sin(2*PI*342*t)))
 if typ.startswith('tom'):
  t=tvec(.36);p=phase(v*float(typ[3:])*(1+.32*np.exp(-t/.024)))
  return endstop((np.sin(p)+.22*np.sin(p*1.57)+.12*noise(t,[1020,4800])*np.exp(-t/.01))*fade(t,.001,.083))
def hit(tag,when,v,p=0,sw=.001):
 put(drum,when,kit(tag,int(rr(0,7))),v*rr(.965,1.035),p,sw)
# The electric bass has independent pick transient, string dispersion and a sliding attack.
@functools.lru_cache(None)
def ebass(note,hold,gliss,slap):
 t=tvec(hold+.16);hz=pitch(note)
 p=phase(hz*2**((gliss*np.exp(-t/.022)+.14*np.exp(-t/.04))/12))
 a=0.
 for k,g in enumerate([1,.57,.35,.16,.072,.09,.048,.067,.07,.036,.034,.017,.011,.008],1):
  a+=g*np.sin(p*k*(1+.000012*k*k)+.13*k)*np.exp(-t*k*(1.25 if slap else 1.62))
 a+=.12*noise(t,[1100,3900])*np.exp(-t/.009)
 if slap:a+=.17*noise(t,[740,5900])*np.exp(-t/.013)+.24*np.sin(9*p)*np.exp(-t/.025)
 a=np.tanh(a*1.37)*gtramp(t,.0013)*release(t,hold,.019)
 return endstop(fil(a,3800))
@functools.lru_cache(None)
def strat(note,hold,mode):
 t=tvec(hold+.117);f=pitch(note)*rr(.998,1.002)
 p=phase(f*(1+.003*np.exp(-t/.013)+.00056*np.sin(TAU*4*t)))
 x=np.zeros_like(t)
 for k in range(1,min(31,int(15400/f))):
  amp=np.sin(.24*np.pi*k)*np.cos(.147*np.pi*k)*k**-.61
  x+=amp*np.sin(k*(1+.000005*k*k)*p+.08*k)*np.exp(-t*(1.95+.77*k))
 x+=.17*noise(t,[1800,6800])*np.exp(-t/.008)
 w=np.tanh(1.28*x)*gtramp(t,.00045)*release(t,hold,.012 if mode else .02)
 w=hp(fil(w,5300),180)
 return endstop(w)
@functools.lru_cache(None)
def rhodes(note,hold):
 t=tvec(hold+.32);f=pitch(note);p=TAU*f*t
 m=.83*np.exp(-t/.15)*np.sin(p*2.001)+.31*np.exp(-t/.046)*np.sin(p*5.011)
 x=.88*np.sin(p+m)+.18*np.sin(2*p-.4)+.07*np.sin(3*p+1.2)
 x+=.048*np.sin(7.04*p)*np.exp(-t/.17)
 return endstop(x*fade(t,.0027,.7)*release(t,hold,.05))
@functools.lru_cache(None)
def horn(note,hold,drop,voice):
 t=tvec(hold+.155);f=pitch(note)*rr(.996,1.004)
 bend=-rr(.18,.53)*np.exp(-t/.017)+.058*np.sin(TAU*rr(4.3,5.3)*t+rr(0,TAU))*np.minimum(1,t*4)
 if drop:bend-=drop*np.maximum(0,(t-hold+.12)/.16)**1.47
 p=phase(f*2**(bend/12));x=0.
 for k in range(1,min(34,round(16000/f))):
  gain=k**(-.85 if voice else -.69)*(.38+.9*np.exp(-((k*f-1320)/1120)**2))
  x=x+gain*np.sin(p*k+.12*k+.05*np.sin(5*t))*(.53+.47*np.exp(-t*k*.37))
 x+=.044*noise(t,[1100,4800])*np.exp(-t/.064)
 x=np.tanh(x*1.31)
 return endstop(x*fade(t,rr(.007,.013),1.2)*release(t,hold,.024))
def guitar(when,chord,v=.2,hold=.075,up=False):
 for j,note in enumerate(chord[::-1] if up else chord):
  put(keys,when+.004*j,strat(note,hold,1),v*rr(.88,1.08),-.53+rr(-.1,.05),.0019)
 put(keys,when-.001,kit('scratch',1),v*.55,-.57)
def chordpad(when,chord,v=.15,hold=.32):
 for j,note in enumerate(chord):
  put(keys,when+rr(0,.009),rhodes(note,hold),v*rr(.85,1.05),.44+(j-1.5)*.13)
def brass(when,chord,v=.19,hold=.18,down=0):
 for j,note in enumerate(chord):
  for r in [0,1]:
   pan=.65*(j/max(1,len(chord)-1)-.5)+(.19 if r else -.19)
   put(riffs,when+.004*r+rr(-.003,.003),horn(note,hold,down,r),v*(.62 if j==len(chord)-1 else .49),pan)
def low(when,note,vol=.46,hold=.19,gliss=0,slap=False):
 put(bass,when,ebass(note,hold,gliss,slap),vol*rr(.96,1.02),0,.002)
# Chords written from fifths / guide tones upwards, leaving space for the kick.
G=(31,(58,62,65,69)); C=(36,(58,62,64,69)); F=(29,(57,60,64,67))
D7=(38,(54,60,65,69)); A=(33,(55,60,64,67)); BB=(34,(57,60,62,65))
Eb=(39,(55,58,62,65)); D9=(38,(54,60,63,69))
cycle=[G,C,G,C,G,C,F,D7,G,C,G,C,Eb,BB,A,D9]
# The intro leaves space for dialogue unless the dance starts immediately.
if 0 not in dance:
 hit('kick',.002,.96,sw=0); hit('clap',0,.42,.12);low(.001,31,.46,.30,-2,True)
 brass(.002,[53,58,62,67],.33,.17,1)
 guitar(.006,G[1],.168,.102)
if 1 not in dance and BAR<H:
 hit('rim',BAR,.64);hit('kick',BAR,.66);low(BAR,38,.44,.16,3,True)
 brass(BAR,[54,60,63,69],.255,.34,4.65)
 if 2*BAR<=H:
  hit('tom144',29*STEP-.003,.285,.25);hit('tom112',30*STEP,.36,-.16);hit('hh',31*STEP,.13)
bnotes=[
 [(0,0,.34),(3,12,.102),(5,0,.105),(6,7,.17),(8,0,.22),(10,12,.114),(12,10,.16),(14,7,.15),(15,5,.08)],
 [(0,0,.34),(3,12,.09),(4,0,.16),(6,7,.19),(8,0,.21),(11,12,.112),(12,10,.16),(14,4,.17)],
 [(0,0,.47),(4,12,.16),(6,0,.095),(7,3,.104),(8,5,.214),(10,7,.195),(13,10,.13),(15,12,.085)],
 [(0,0,.32),(3,12,.086),(5,0,.095),(6,4,.166),(8,7,.245),(11,12,.11),(13,10,.10),(14,7,.145)]]
def timing(t,k):return t+k*STEP+(.007 if k%2 else 0)
def hook(t,q,hot=False):
 # Short syncopated calls. No held melody runs over the lead dialogue.
 calls=[
  [(0,[53,58,62,67],.13),(3,[55,62,65,70],.11),(6,[58,62,67,74],.23)],
  [(10,[55,58,64,69],.095),(12,[58,62,67,72],.17),(14,[55,58,64,69],.15)],
  [(2,[58,62,65,70],.092),(4,[53,58,62,67],.12),(7,[55,58,62,65],.27)],
  [(8,[54,60,65,69],.13),(11,[54,60,63,69],.13),(14,[54,60,63,72],.135)]]
 for k,ns,d in calls[q]:
  when=timing(t,k)
  if when<H-.17:brass(when,ns,.226 if hot else .159,d,.5 if d>.15 else 0)
def dance_hook(t,index,ch,stop):
 # Pickup half a beat before bar nine, then alternate 1.5 and 2.5 beats.
 phrase=index%12
 if phrase<8:
  notes=(0,3,6,11) if phrase%2==0 else (0,6,10,14)
 else:
  notes=(4,14) if phrase<11 else (4,8,12)
 for k in notes:
  when=t+k*STEP
  if when<min(stop,H-.17):
   strong=k in (0,4,6,14)
   voicing=ch if k in (0,4,10) else (*ch[1:],ch[0]+12)
   brass(when,voicing,.246 if strong else .168,.36*BEAT if strong else .18*BEAT)
for b in range(BARS):
 if b<2 and b not in dance:continue
 t=b*BAR;i=b-2;q=i%4;bar=i%16;last=b>=BARS-4
 if t>=H-.12:break
 if b in dance:
  index,stop=dance[b]
  bar=index%8;q=bar%4
  root,ch=[G,C,G,D7][q]
 elif last:q=b-(BARS-4);root,ch=[G,C,G,D7][q]
 else:root,ch=cycle[bar]
 thin=bar in (8,9) and not last
 fill=(bar%4==3) or (q==3 and last)
 off=(bar==7 or bar==15) and not last and b not in dance
 def on(k):return timing(t,k)<H-.105 and not(off and k>12)
 def perc(tag,k,v,p=0,jitter=.002):
  if on(k):hit(tag,timing(t,k),v,p,jitter)
 for k in [0,4,8,12] if not thin else [0,6,10]:
  perc('kick',k,.87 if k==0 else .77,jitter=.00025)
 if bar in [1,5,10,13] or last:perc('kick',11,.47)
 for k in (4,12):
  perc('snare',k,.51 if thin else .57,-.04)
  perc('clap',k+.015,.40 if thin else .455,.25)
  perc('clap',k+.073,.27,-.36)
 if bar in [0,4,8,12] or (last and q==0):perc('crash',0,.145,.16)
 for k in range(16):
  if k%2==0:
   opened=(k%4==2 and not thin and (k in [6,14] or bar>3))
   perc('open' if opened else 'hh',k,.099 if opened else (.124 if k%4==2 else .068),-.31)
  elif k in [3,7,11,15] and (bar%4 in [1,2] or last):perc('hh',k,.045,-.31)
  if not thin:
   perc('shaker',k-.065,[.071,.041,.104,.066][k%4],.5,.004)
  if (last or bar in (4,5,6,7,12,13,14,15)) and k%4==2:perc('tamb',k,.063,.26)
 if not thin:
  for k in ([3,9,15] if q%2 else [7,10]):perc('snare',k,.106,-.16)
 if fill:
  for k,f in [(10,157),(11,131),(14,112),(15,92)]:perc('tom'+str(f),k,.27 if k<13 else .41,(12-k)*.14)
  if off:perc('open',12,.17)
 for k,interval,hold in bnotes[q]:
  if not on(k) or thin and k in [3,5,11,14]:continue
  if interval==3 and root==36:interval=4
  if interval==4 and root==31:interval=3
  if root==29 and interval==10:interval=9
  if root==39 and interval==10:interval=9
  if k==15 and not last and b not in dance:interval=cycle[(bar+1)%16][0]+(12 if root<33 else 0)-root-1
  low(timing(t,k),root+interval,.47 if interval==0 else .373,min(hold*2*BEAT,max(.05,H-.045-timing(t,k))),-2 if k==0 and q==0 else 0,interval>=10)
 if not thin or q==1:
  for k in [[2,6,9,11,14],[2,5,7,10,14],[2,6,10,11,14],[2,6,10,13,15]][q]:
   if on(k):guitar(timing(t,k),ch,.141 if k%2==0 else .094,.091 if k%2==0 else .04,k%2)
  for k in [1,4,7,12,13]:
   if on(k):put(keys,timing(t,k),kit('scratch',k%6),.059,-.48,.002)
 if bar>=2 or last:
  for k in [0,7,12] if thin else [0,7]:
   if on(k):chordpad(timing(t,k),ch,.097 if thin else .073,min(.45,H-timing(t,k)-.035))
 if b in dance:dance_hook(t,index,ch,stop)
 elif last or bar in [0,5,10]:hook(t,q,last)
 elif bar in [3,6,11,14] and on(10):
  brass(t+10*STEP,ch,.14,.135)
  if on(13):brass(t+13*STEP+.005,ch,.15,.142,1)
 if off:
  low(t+3*BEAT,38,.3,.099,3);brass(t+3*BEAT,D9[1],.165,.139,2)
# Final stop and a tight, descending lead-up to the last chord.
for n,step in enumerate([3*STEP,2*STEP,STEP]):
 hit('tom'+str([143,116,92][n]),H-step,.318,[.35,0,-.4][n])
hit('kick',H,.956);hit('snare',H,.57);hit('clap',H,.418);hit('crash',H,.21,-.12)
low(H,31,.54,.39,-2,True);brass(H,[53,58,62,67,74],.322,.302,2.9)
chordpad(H,G[1],.138,.4);guitar(H,G[1],.22,.25)
# Short room reflections, diffuse plate, side-to-side guitar return.
def room(bus,wet=.14,rt=.55,delay=0.):
 dry=bus.copy()
 for i in range(2):
  t=tvec(rt); ir=fil(hp(rng.standard_normal(len(t)),310),7900)
  ir*=fade(t,.017,rt/6.5);ir[t<.012]=0; ir*=wet/np.sqrt(np.sum(ir*ir))
  bus[:,i]+=iconv(.6*dry[:,i]+.4*dry[:,1-i],ir.astype(np.float32))
  for dt,g in [(0.017+.005*i,.31),(.035-.003*i,.21),(.062+.009*i,.14)]:
   k=round(S*dt);bus[k:,i]+=g*wet*dry[:-k,1-i]
  if delay:
   k=round(S*3*STEP)
   if k<N:bus[k:,i]+=delay*fil(dry[:-k,1-i],3300)
room(drum,.137,.62)
room(keys,.167,.81,.095);room(riffs,.248,.865,.095)
def process(bus,lo,hi,g):
 for i in range(2):
  u=fil(hp(bus[:,i],lo),hi)
  bus[:,i]=np.tanh(u*g)/g
process(drum,30,16700,1.08);process(bass,33,6200,1.22)
process(keys,160,11900,.96);process(riffs,176,11700,1.05)
# Gentle bass ducking opens the downbeat.
t=np.arange(N)/S
bass*=np.where(t>2*BAR,1-.215*np.exp(-(t%BEAT)/.065),1)[:,None]
bass*=1.013;keys*=.886;riffs*=.848
env=np.ones(N)
for a,b in breaks:
 env*=np.clip(np.maximum((a-t)/.039,(t-b)/.014),0,1)
env*=np.clip((D-t)/min(.29,(D-H)*.45),0,1)**1.5
env*=np.clip(t/.0009,0,1)
full=drum+bass+keys+riffs
# Stereo linked, shared master saturation is distributed among the stems.
level=np.maximum(abs(full[:,0]),abs(full[:,1]))
env*=np.tanh(level*.99)/(np.maximum(level,1e-8)*.99)
peak=np.max(level*env)
if not peak>0:ap.error("No music left after applying --breaks.")
gain=.852/peak
if args.verse_db:
 # Keep the chorus level intact. Lift over the last 220 ms of the count-in,
 # then settle under the next line. All stems share the same gain curve.
 lift=np.zeros(N,dtype='f')
 for a,b in windows:
  span=slice(max(0,math.floor((a-.22)*S)),min(N,math.ceil((b+.12)*S)))
  u=t[span]
  ramp=np.clip(np.minimum((u-a)/.22+1,(b-u)/.12+1),0,1)
  np.maximum(lift[span],ramp,out=lift[span])
 env*=np.power(10.,args.verse_db*(1.-lift)/20)
en=(env*gain).astype('f')[:,None]
for name,wave in [('score',full),('drums',drum),('band',bass+keys+riffs),('bass',bass),('chords',keys),('horns',riffs)]:
 w=wave*en
 if name in ['score','drums','band']:sf.write(out/(name+'.wav'),w,S,subtype='PCM_24')
 print(name,'peak / rms',round(20*np.log10(abs(w).max()),2),round(10*np.log10((w**2).mean()),2))
print(D,'seconds, final accent',H,'seconds, BPM',args.bpm)
