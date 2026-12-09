import math,itertools
import numpy as np
from PySide6.QtCore import Qt,QRectF,QPointF
from PySide6.QtGui import QPainter,QColor,QPen,QRadialGradient,QPixmap,QLinearGradient
from PySide6.QtWidgets import QWidget,QHBoxLayout,QComboBox,QPushButton,QSlider,QCheckBox

class View(QWidget):
    """Depth-sorted shaded sphere preview; sampled geometry, not a full renderer."""
    def __init__(self):
        super().__init__();self.points=None;self.grains=[];self.rx=.35;self.ry=.55;self.scale=1.;self.last=None;self.pan=np.zeros(2);self.cache={};self.count=0
        self.setMinimumSize(300,230)
        self.bar=QWidget(self);row=QHBoxLayout(self.bar);row.setContentsMargins(6,4,6,4)
        self.coloring=QComboBox();self.coloring.addItems(['晶粒配色','元素配色']);self.coloring.setCurrentIndex(1);row.addWidget(self.coloring)
        self.theme=QComboBox();self.theme.addItems(['浅色背景','深色背景']);row.addWidget(self.theme)
        self.radius=QSlider(Qt.Orientation.Horizontal);self.radius.setRange(2,12);self.radius.setValue(5);self.radius.setMaximumWidth(85);self.radius.setToolTip('显示球半径（像素）；不代表原子物理半径');row.addWidget(self.radius)
        reset=QPushButton('复位');reset.clicked.connect(self.reset);row.addWidget(reset)
        self.cell_box=QCheckBox('晶胞');self.cell_box.setChecked(False);self.cell_box.toggled.connect(self.update);row.addWidget(self.cell_box)
        self.coloring.currentIndexChanged.connect(self.update);self.theme.currentIndexChanged.connect(self.update);self.radius.valueChanged.connect(self.update)
    def resizeEvent(self,e):self.bar.setGeometry(0,0,self.width(),44)
    def reset(self):self.rx=.35;self.ry=.55;self.scale=1.;self.pan[:]=0;self.update()
    def load(self,d):
        points=np.array(d['points'],dtype=float);self.count=d['count'];self.grains=d['grains'];self.species=d.get('species',['']*len(points))
        if not len(points):self.points=None;self.update();return
        cell=np.array(d['cell']);corners=np.array([cell[:,:3]@v+cell[:,3] for v in itertools.product([0,1],repeat=3)])
        center=(points.min(0)+points.max(0))/2;span=max(np.ptp(points,axis=0).max(),1)
        self.world_center=center;self.world_span=span;self.points=(points-center)/span;self.corners=(corners-center)/span;self.update()
    def mousePressEvent(self,e):self.last=e.position()
    def mouseMoveEvent(self,e):
        if self.last is None:return
        delta=e.position()-self.last
        if e.modifiers()&Qt.KeyboardModifier.ShiftModifier:self.pan+=np.array([delta.x(),delta.y()])
        else:self.ry+=delta.x()*.01;self.rx+=delta.y()*.01
        self.last=e.position();self.update()
    def mouseReleaseEvent(self,e):self.last=None
    def wheelEvent(self,e):self.scale=float(np.clip(self.scale*math.exp(e.angleDelta().y()/1200),.2,8));self.update()
    def sprite(self,color,r):
        key=(color.name(),r)
        if key not in self.cache:
            if len(self.cache)>512:self.cache.clear()
            pix=QPixmap(2*(2*r+4),2*(2*r+4));pix.fill(Qt.GlobalColor.transparent);p=QPainter(pix);p.scale(2,2);p.setRenderHint(QPainter.RenderHint.Antialiasing)
            g=QRadialGradient(QPointF(r+2,r+2),r*1.25,QPointF(r*.65+2,r*.6+2));g.setColorAt(0,color.lighter(175));g.setColorAt(.3,color.lighter(118));g.setColorAt(.7,color);g.setColorAt(1,color.darker(240));p.setBrush(g);p.setPen(Qt.PenStyle.NoPen);p.drawEllipse(QRectF(2,2,2*r,2*r));p.end();pix.setDevicePixelRatio(2);self.cache[key]=pix
        return self.cache[key]
    def paintEvent(self,e):
        q=QPainter(self);q.setRenderHint(QPainter.RenderHint.Antialiasing);dark=self.theme.currentIndex()==1
        bg=QLinearGradient(0,0,0,self.height());bg.setColorAt(0,QColor('#253346' if dark else '#ffffff'));bg.setColorAt(1,QColor('#101825' if dark else '#e5ebf2'));q.fillRect(self.rect(),bg);ink=QColor('#cbd5e1' if dark else '#526275');q.setPen(ink)
        if self.points is None:q.drawText(self.rect(),Qt.AlignmentFlag.AlignCenter,'选择模型并执行步骤，或打开结构');return
        a,b=self.rx,self.ry;r=np.array([[math.cos(b),0,math.sin(b)],[0,1,0],[-math.sin(b),0,math.cos(b)]])@np.array([[1,0,0],[0,math.cos(a),-math.sin(a)],[0,math.sin(a),math.cos(a)]])
        scale=min(self.width(),self.height()-60)*.72*self.scale;origin=np.array([self.width()/2,self.height()/2+18])+self.pan
        xyz=self.points@r.T;box=self.corners@r.T
        screen=lambda v:QPointF(origin[0]+v[0]*scale,origin[1]-v[1]*scale)
        q.setPen(QPen(QColor('#75879c'),.8))
        for i in range(8):
            for j in range(i+1,8):
                if self.cell_box.isChecked() and (i^j) in (1,2,4):q.drawLine(screen(box[i]),screen(box[j]))
        colors={'Cu':'#d78d57','Al':'#a7b5c8','Au':'#e6bf42','Fe':'#b5b8bf','Ni':'#71aa87','C':'#505861','O':'#e34c4c','Na':'#9577d8','Cl':'#5ab95b','Sr':'#9bb958','Ti':'#8f9daf','Si':'#8b9cce','W':'#7587a3','Ta':'#68a7bc'}
        order=np.argsort(xyz[:,2])
        if self.last is not None and len(order)>3000:order=order[::math.ceil(len(order)/3000)]
        q.save();q.setClipRect(0,44,self.width(),max(1,self.height()-74))
        radii={'Cu':1.32,'Al':1.21,'Au':1.36,'Fe':1.24,'Ni':1.24,'C':.76,'O':.66,'Si':1.11,'Na':1.66,'Cl':1.02,'Sr':1.95,'Ti':1.60}
        for i in order:
            color=QColor(colors.get(self.species[i],'#8faac5')) if self.coloring.currentIndex() else QColor.fromHsv((int(self.grains[i])*47+185)%360,135,215)
            radius=max(1,min(90,round(radii.get(self.species[i],1.2)/getattr(self,'world_span',20)*scale*self.radius.value()/5)));pix=self.sprite(color,radius);pt=screen(xyz[i]);q.drawPixmap(int(pt.x()-radius-2),int(pt.y()-radius-2),pix)
        q.restore()
        if self.coloring.currentIndex()==1:
            x=12
            for element in sorted(set(self.species))[:10]:
                q.setPen(Qt.PenStyle.NoPen);q.setBrush(QColor(colors.get(element,'#8faac5')));q.drawEllipse(QPointF(x+5,60),4,4);q.setPen(ink);q.drawText(x+14,65,element);x+=48
        for i,(label,color) in enumerate(zip('XYZ',['#e35b65','#57b782','#5b9de3'])):
            v=r[:,i];q.setPen(QPen(QColor(color),2));q.drawLine(QPointF(38,self.height()-55),QPointF(38+v[0]*26,self.height()-55-v[1]*26));q.drawText(QPointF(38+v[0]*34,self.height()-55-v[1]*34),label)
        q.setPen(ink);q.drawText(12,self.height()-13,f'预览 {len(self.points):,} / 共 {self.count:,} 原子  ·  拖动旋转  Shift 平移  滚轮缩放')
