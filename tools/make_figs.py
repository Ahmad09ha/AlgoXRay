from PIL import Image
import sys
d=sys.argv[1].rstrip('/') + '/'
S=2
def crop(name, top, a, b):
    im=Image.open(d+name).convert('RGB')
    return im.crop((0, int((a-top)*S), im.size[0], int((b-top)*S)))
T=1037.59375
j=crop('938D-judgment.png', T, T, 1470)
h=crop('938D-hints.png', T, 1183, 1274)
f1=Image.new('RGB',(j.size[0], j.size[1]+h.size[1]),'white'); f1.paste(j,(0,0)); f1.paste(h,(0,j.size[1]))
f2=crop('938D-trace.png', T, 1238, 1944); f2=f2.crop((int(f2.size[0]*0.40),0,f2.size[0],f2.size[1]))
for n,f in (('fig1',f1),('fig2',f2)):
    f.save(d+n+'.jpg','JPEG',quality=88,optimize=True)
    g=f.convert('L'); px=list(g.resize((200, max(1,f.size[1]*200//f.size[0]))).getdata())
    print(n, f.size, sum(1 for p in px if p<200)/len(px))