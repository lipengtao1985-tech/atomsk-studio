"""GPU sphere-impostor renderer: one draw call, analytic depth and lighting."""
import os,sys,math,ctypes,time
from pathlib import Path
import numpy as np
from PySide6.QtCore import Qt,QPointF
from PySide6.QtGui import QSurfaceFormat,QPainter,QColor,QPen
from PySide6.QtWidgets import QWidget,QHBoxLayout,QComboBox,QPushButton,QSlider,QCheckBox
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from cpu_atom_view import View as CPUView
from dxa_panel import DXAPanel
sys.path.insert(0,str(Path(__file__).parent/'gpu-runtime'))
from OpenGL import GL as gl
from OpenGL.GL.shaders import compileProgram,compileShader
COLORS={'Cu':'#d78d57','Au':'#e6bd45','Al':'#a7b5c8','Fe':'#9ca9ba','Ni':'#71aa87','C':'#505861','O':'#e34c4c','Na':'#9577d8','Cl':'#5ab95b','Sr':'#9bb958','Ti':'#8f9daf','Si':'#8b9cce'}
RADII={'Cu':1.32,'Au':1.36,'Al':1.21,'Fe':1.24,'Ni':1.24,'C':.76,'O':.66,'Na':1.66,'Cl':1.02,'Sr':1.95,'Ti':1.60,'Si':1.11}
VERT='''#version 330 core
layout(location=0) in vec3 pos;
layout(location=1) in vec3 color;
layout(location=2) in float radius;
uniform mat3 rotation;
uniform vec2 viewport;
uniform vec2 pan;
uniform float pixels;
uniform float sizeFactor;
uniform float pixelRatio;
out vec3 atomColor;
out float atomZ;
out float atomRadius;
void main(){vec3 p=rotation*pos;atomRadius=radius*sizeFactor;atomColor=color;atomZ=p.z;
gl_Position=vec4((2.0*p.x*pixels+2.0*pan.x)/viewport.x,(2.0*p.y*pixels-2.0*pan.y-36.0)/viewport.y,-p.z/4.0,1.0);
gl_PointSize=max(1.5,2.0*atomRadius*pixels*pixelRatio);}
'''
FRAG='''#version 330 core
in vec3 atomColor;in float atomZ;in float atomRadius;
out vec4 fragColor;
void main(){vec2 uv=gl_PointCoord*2.0-1.0;uv.y=-uv.y;float rr=dot(uv,uv);if(rr>1.0)discard;
vec3 n=vec3(uv,sqrt(max(0.0,1.0-rr)));vec3 light=normalize(vec3(-0.4,0.65,1.0));
float diffuse=max(dot(n,light),0.0);float spec=pow(max(dot(n,normalize(light+vec3(0,0,1))),0.0),48.0);
vec3 shaded=atomColor*(0.27+0.73*diffuse)+vec3(0.32)*spec;
float edge=1.0-smoothstep(1.0-fwidth(rr),1.0,rr);
fragColor=vec4(shaded,edge);gl_FragDepth=0.5-(atomZ+n.z*atomRadius)/8.0;}
'''
LINE_VERT='''#version 330 core
layout(location=0) in vec3 pos;layout(location=1) in vec3 color;
uniform mat3 rotation;uniform vec2 viewport;uniform vec2 pan;uniform float pixels;
out vec3 lineColor;
void main(){vec3 p=rotation*pos;lineColor=color;gl_Position=vec4((2.0*p.x*pixels+2.0*pan.x)/viewport.x,(2.0*p.y*pixels-2.0*pan.y-36.0)/viewport.y,-p.z/4.0,1.0);}
'''
LINE_GEOM='''#version 330 core
layout(lines) in;layout(triangle_strip,max_vertices=4) out;
in vec3 lineColor[];out vec3 ribbonColor;uniform vec2 viewport;
void main(){vec4 a=gl_in[0].gl_Position,b=gl_in[1].gl_Position;
vec2 delta=(b.xy-a.xy)*viewport;if(length(delta)<0.00001)return;
vec2 tangent=normalize(delta);vec2 offset=vec2(-tangent.y,tangent.x)*3.0/viewport;
ribbonColor=lineColor[0];gl_Position=a+vec4(offset,0,0);EmitVertex();gl_Position=a-vec4(offset,0,0);EmitVertex();
ribbonColor=lineColor[1];gl_Position=b+vec4(offset,0,0);EmitVertex();gl_Position=b-vec4(offset,0,0);EmitVertex();EndPrimitive();}
'''
LINE_FRAG='''#version 330 core
in vec3 ribbonColor;out vec4 fragColor;
void main(){fragColor=vec4(ribbonColor,1.0);}
'''
class GPUView(QOpenGLWidget):
    def __init__(self):
        super().__init__();fmt=QSurfaceFormat();fmt.setVersion(3,3);fmt.setProfile(QSurfaceFormat.OpenGLContextProfile.CoreProfile);fmt.setDepthBufferSize(24);fmt.setSamples(4);self.setFormat(fmt)
        self.points=None;self.grains=[];self.species=[];self.rx=.35;self.ry=.55;self.scale=1.;self.last=None;self.pan=np.zeros(2);self.cache={};self.count=0;self.dirty=True;self.program=None;self.error='';self.renderer='OpenGL 初始化中';self.draw_ms=0;self.setMinimumSize(300,230)
        self.bar=QWidget(self);row=QHBoxLayout(self.bar);row.setContentsMargins(6,4,6,4)
        self.coloring=QComboBox();self.coloring.addItems(['晶粒配色','元素配色']);self.coloring.setCurrentIndex(1);row.addWidget(self.coloring)
        self.theme=QComboBox();self.theme.addItems(['浅色背景','深色背景']);row.addWidget(self.theme)
        self.radius=QSlider(Qt.Orientation.Horizontal);self.radius.setRange(2,12);self.radius.setValue(5);self.radius.setMaximumWidth(85);self.radius.setToolTip('原子显示半径倍率，不改变结构');row.addWidget(self.radius)
        reset=QPushButton('复位');reset.clicked.connect(self.reset);row.addWidget(reset)
        self.cell_box=QCheckBox('晶胞');self.cell_box.toggled.connect(self.update);row.addWidget(self.cell_box)
        self.coloring.currentIndexChanged.connect(self.recolor);self.theme.currentIndexChanged.connect(self.update);self.radius.valueChanged.connect(self.update)
        self.dxa_dirty=True;self.dxa_vertices=0;self.dxa=DXAPanel(self)
        dxa_button=QPushButton('DXA');dxa_button.setToolTip('提取位错线、Burgers 矢量及长度');dxa_button.clicked.connect(self.dxa.show);row.addWidget(dxa_button)
    def resizeEvent(self,event):
        super().resizeEvent(event);self.bar.setGeometry(0,0,self.width(),44);self.bar.raise_()
    reset=CPUView.reset
    mousePressEvent=CPUView.mousePressEvent
    mouseMoveEvent=CPUView.mouseMoveEvent
    mouseReleaseEvent=CPUView.mouseReleaseEvent
    wheelEvent=CPUView.wheelEvent
    def recolor(self):self.dirty=True;self.update()
    def load(self,data):
        self.dxa.load(data)
        d=dict(data);cache=d.get('gpu_geometry')
        if cache and Path(cache).is_file() and Path(cache).stat().st_size<512*1024*1024:
            with np.load(cache,allow_pickle=False) as full:
                points=full['points'];ids=full['types'];names=full['names'];grains=full['grains']
                if len(points)>5000000 or len(points)!=d['count'] or points.shape!=(len(points),3) or not np.isfinite(points).all():raise ValueError('GPU几何缓存校验失败')
                d.update(points=points,species=names[ids],grains=grains)
        CPUView.load(self,d);self.dirty=True
    def initializeGL(self):
        try:
            self.renderer=gl.glGetString(gl.GL_RENDERER).decode();self.gl_version=gl.glGetString(gl.GL_VERSION).decode()
            self.program=compileProgram(compileShader(VERT,gl.GL_VERTEX_SHADER),compileShader(FRAG,gl.GL_FRAGMENT_SHADER))
            self.vao=gl.glGenVertexArrays(1);self.vbo=gl.glGenBuffers(1);self.dirty=True
            self.line_program=compileProgram(compileShader(LINE_VERT,gl.GL_VERTEX_SHADER),compileShader(LINE_GEOM,gl.GL_GEOMETRY_SHADER),compileShader(LINE_FRAG,gl.GL_FRAGMENT_SHADER))
            self.line_vao=gl.glGenVertexArrays(1);self.line_vbo=gl.glGenBuffers(1);self.dxa_dirty=True
            self.context().aboutToBeDestroyed.connect(self.cleanup)
        except Exception as error:self.error=str(error);self.program=None
    def cleanup(self):
        self.dxa.cancel()
        self.makeCurrent()
        if getattr(self,'line_program',None):
            gl.glDeleteBuffers(1,[self.line_vbo]);gl.glDeleteVertexArrays(1,[self.line_vao]);gl.glDeleteProgram(self.line_program);self.line_program=None
        if self.program:
            gl.glDeleteBuffers(1,[self.vbo]);gl.glDeleteVertexArrays(1,[self.vao]);gl.glDeleteProgram(self.program);self.program=None
        self.doneCurrent()
    def upload(self):
        n=len(self.points);buffer=np.zeros((n,7),dtype=np.float32);buffer[:,:3]=self.points
        labels=np.asarray(self.species);self.legend=sorted(set(labels))
        for name in self.legend:
            mask=labels==name;c=QColor(COLORS.get(name,'#8faac5'));buffer[mask,3:6]=c.getRgbF()[:3];buffer[mask,6]=RADII.get(name,1.2)/self.world_span
        if self.coloring.currentIndex()==0:
            grains=np.asarray(self.grains)
            for gid in np.unique(grains):buffer[grains==gid,3:6]=QColor.fromHsv((int(gid)*47+185)%360,135,215).getRgbF()[:3]
        gl.glBindVertexArray(self.vao);gl.glBindBuffer(gl.GL_ARRAY_BUFFER,self.vbo);gl.glBufferData(gl.GL_ARRAY_BUFFER,buffer.nbytes,buffer,gl.GL_STATIC_DRAW)
        for loc,size,offset in [(0,3,0),(1,3,12),(2,1,24)]:gl.glEnableVertexAttribArray(loc);gl.glVertexAttribPointer(loc,size,gl.GL_FLOAT,False,28,ctypes.c_void_p(offset))
        gl.glBindVertexArray(0);self.dirty=False
    def paintGL(self):
        start=time.perf_counter();dark=self.theme.currentIndex()==1
        bg=(.055,.075,.11,1) if dark else (.965,.974,.985,1);gl.glClearColor(*bg);gl.glClear(gl.GL_COLOR_BUFFER_BIT|gl.GL_DEPTH_BUFFER_BIT)
        a,b=self.rx,self.ry;rotation=np.array([[math.cos(b),0,math.sin(b)],[0,1,0],[-math.sin(b),0,math.cos(b)]])@np.array([[1,0,0],[0,math.cos(a),-math.sin(a)],[0,math.sin(a),math.cos(a)]])
        pixels=min(self.width(),self.height()-60)*.72*self.scale
        if self.program and self.points is not None:
            if self.dirty:self.upload()
            gl.glEnable(gl.GL_DEPTH_TEST);gl.glDepthFunc(gl.GL_LESS);gl.glEnable(gl.GL_PROGRAM_POINT_SIZE);gl.glEnable(gl.GL_BLEND);gl.glBlendFunc(gl.GL_SRC_ALPHA,gl.GL_ONE_MINUS_SRC_ALPHA)
            gl.glUseProgram(self.program)
            gl.glUniformMatrix3fv(gl.glGetUniformLocation(self.program,'rotation'),1,True,np.asarray(rotation,dtype=np.float32))
            gl.glUniform2f(gl.glGetUniformLocation(self.program,'viewport'),self.width(),self.height());gl.glUniform2f(gl.glGetUniformLocation(self.program,'pan'),*self.pan)
            gl.glUniform1f(gl.glGetUniformLocation(self.program,'pixelRatio'),self.devicePixelRatioF());gl.glUniform1f(gl.glGetUniformLocation(self.program,'pixels'),pixels);gl.glUniform1f(gl.glGetUniformLocation(self.program,'sizeFactor'),self.radius.value()/5)
            gl.glBindVertexArray(self.vao)
            if not (self.dxa.result and self.dxa.only.isChecked()):gl.glDrawArrays(gl.GL_POINTS,0,len(self.points))
            gl.glBindVertexArray(0);gl.glUseProgram(0)
            self.draw_dxa(rotation,pixels)
            gl.glDisable(gl.GL_DEPTH_TEST)
        self.draw_ms=(time.perf_counter()-start)*1000
        painter=QPainter(self);painter.setRenderHint(QPainter.RenderHint.Antialiasing);ink=QColor('#dce5ef' if dark else '#38495c');painter.setPen(ink)
        if self.error:painter.drawText(self.rect(),Qt.AlignmentFlag.AlignCenter,'GPU初始化失败：'+self.error[:180])
        elif self.points is None:painter.drawText(self.rect(),Qt.AlignmentFlag.AlignCenter,'GPU画布 · 等待结构')
        else:
            origin=np.array([self.width()/2,self.height()/2+18])+self.pan
            screen=lambda v:QPointF(origin[0]+v[0]*pixels,origin[1]-v[1]*pixels)
            if self.cell_box.isChecked():
                box=self.corners@rotation.T;painter.setPen(QPen(QColor('#8090a0'),.8))
                for i in range(8):
                    for j in range(i+1,8):
                        if (i^j) in (1,2,4):painter.drawLine(screen(box[i]),screen(box[j]))
            for i,name in enumerate(self.legend[:10]):
                painter.setPen(Qt.PenStyle.NoPen);painter.setBrush(QColor(COLORS.get(name,'#8faac5')));painter.drawEllipse(QPointF(17+i*48,60),4,4);painter.setPen(ink);painter.drawText(26+i*48,65,name)
        painter.setPen(ink);n=0 if self.points is None else len(self.points);painter.drawText(12,self.height()-14,f'{self.renderer}  |  显示 {n:,} / {self.count:,} 原子');painter.end()

    def draw_dxa(self,rotation,pixels):
        if not self.dxa.result or not self.dxa.visible.isChecked():return
        if self.dxa_dirty:
            chunks=[]
            for segment in self.dxa.result['segments']:
                points=np.asarray(segment['edges'],dtype=np.float32).reshape(-1,3)
                chunk=np.empty((len(points),6),dtype=np.float32);chunk[:,:3]=(points-self.world_center)/self.world_span
                chunk[:,3:]=QColor.fromHsv((segment['id']*97+135)%360,220,210).getRgbF()[:3];chunks.append(chunk)
            buffer=np.concatenate(chunks) if chunks else np.empty((0,6),dtype=np.float32);self.dxa_vertices=len(buffer)
            gl.glBindVertexArray(self.line_vao);gl.glBindBuffer(gl.GL_ARRAY_BUFFER,self.line_vbo);gl.glBufferData(gl.GL_ARRAY_BUFFER,buffer.nbytes,buffer,gl.GL_STATIC_DRAW)
            for loc,offset in [(0,0),(1,12)]:gl.glEnableVertexAttribArray(loc);gl.glVertexAttribPointer(loc,3,gl.GL_FLOAT,False,24,ctypes.c_void_p(offset))
            gl.glBindVertexArray(0);self.dxa_dirty=False
        if self.dxa.xray.isChecked():gl.glDisable(gl.GL_DEPTH_TEST)
        program=self.line_program;gl.glUseProgram(program)
        gl.glUniformMatrix3fv(gl.glGetUniformLocation(program,'rotation'),1,True,np.asarray(rotation,dtype=np.float32))
        gl.glUniform2f(gl.glGetUniformLocation(program,'viewport'),self.width(),self.height());gl.glUniform2f(gl.glGetUniformLocation(program,'pan'),*self.pan);gl.glUniform1f(gl.glGetUniformLocation(program,'pixels'),pixels)
        gl.glBindVertexArray(self.line_vao);gl.glDrawArrays(gl.GL_LINES,0,self.dxa_vertices);gl.glBindVertexArray(0);gl.glUseProgram(0)
