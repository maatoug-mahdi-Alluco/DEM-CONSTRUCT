import os
os.environ['QT_API'] = 'pyside6'
import sys, re, sqlite3, math, unicodedata
from pathlib import Path
from PySide6.QtWidgets import *
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
import pyvista as pv
from pyvistaqt import QtInteractor
from openpyxl import load_workbook
from rapidfuzz import fuzz

BASE = Path.home() / 'DEM_Warehouse'
BASE.mkdir(exist_ok=True)

def norm(s):
    return re.sub('[^A-Z0-9]', '', unicodedata.normalize('NFKD', str(s or '')).upper())

def locations():
    result = {}
    for i in range(1,8):
        for n in range(1,5):
            for p in ('AG','AD','RG','RD'):
                result[f'A{i}-N{n:02}-{p}'] = ((i*2.6+(-.48 if p.endswith('G') else .48), -.42 if p.startswith('A') else .42, n*.65), (.88,.75,.47))
    for i in range(1,4):
        for t in range(1,6):
            for n in range(1,7):
                for p in ('G','D'):
                    result[f'B{i}-T{t:02}-N{n:02}-{p}'] = (((t-1)*3.5, 5+(i-1)*3+(-.5 if p=='G' else .5), n*.55), (3.2,.85,.36))
    return result

LOC = locations()
STYLE = '''QWidget {background:#111820;color:#e6edf5;font-family:Segoe UI;font-size:13px;} QPushButton {background:#26394b;border:1px solid #40566b;border-radius:6px;padding:9px;} QPushButton:hover {background:#38546d;} QLineEdit,QListWidget,QTableWidget {background:#1b2835;border:1px solid #40566b;border-radius:6px;padding:8px;} QHeaderView::section {background:#26394b;padding:8px;border:0;} QFrame#panel {background:#1b2530;border:1px solid #34485a;border-radius:8px;}'''

class Warehouse(QMainWindow):
    def __init__(self):
        super().__init__()
        self.db=sqlite3.connect(BASE/'stock.db')
        self.db.execute('CREATE TABLE IF NOT EXISTS stock (reference TEXT, description TEXT, color TEXT, quantity REAL, location TEXT, PRIMARY KEY(reference,location))')
        self.db.commit()
        self.active=None; self.selected=set(); self.actors={}; self.cells={}
        self.setWindowTitle('DEM CONSTRUCT / ALLUCO | Warehouse Studio')
        self.resize(1450,850)
        root=QWidget(); self.setCentralWidget(root); layout=QVBoxLayout(root)
        head=QHBoxLayout(); layout.addLayout(head)
        brand=QLabel('DEM CONSTRUCT  /  ALLUCO'); brand.setStyleSheet('font-size:23px;font-weight:800;')
        logo=Path(__file__).with_name('logo.png')
        if logo.exists(): brand.setPixmap(QPixmap(str(logo)).scaledToHeight(55,Qt.TransformationMode.SmoothTransformation))
        head.addWidget(brand); head.addStretch(); head.addWidget(QLabel('WAREHOUSE STUDIO'))
        nav=QHBoxLayout(); layout.addLayout(nav)
        self.pages=QStackedWidget()
        self.button(nav,'Cartographie',lambda:self.pages.setCurrentIndex(0))
        self.button(nav,'Stock',lambda:self.pages.setCurrentIndex(1))
        nav.addStretch(); self.button(nav,'Importer Excel',self.import_excel)
        self.button(nav,'Charger demo',self.demo)
        self.search=QLineEdit(); self.search.setPlaceholderText('Reference, description, couleur...'); layout.addWidget(self.search)
        self.results=QListWidget(); self.results.setMaximumHeight(150); self.results.hide(); layout.addWidget(self.results)
        layout.addWidget(self.pages,1)
        page=QWidget(); main=QHBoxLayout(page); self.pages.addWidget(page)
        center=QVBoxLayout(); main.addLayout(center,4)
        tools=QHBoxLayout(); center.addLayout(tools)
        self.views=QStackedWidget(); center.addWidget(self.views,1)
        for i,title in enumerate(('Plan 2D','Vue 3D','Photo')):
            self.button(tools,title,lambda i=i:self.views.setCurrentIndex(i))
        self.button(tools,'Vue generale',self.reset_camera)
        scroll=QScrollArea(); scroll.setWidgetResizable(True); content=QWidget(); grid=QGridLayout(content); scroll.setWidget(content); self.views.addWidget(scroll)
        for j,rack in enumerate(sorted({c.split('-')[0] for c in LOC})):
            group=QGroupBox(rack); g=QGridLayout(group); grid.addWidget(group,j//2,j%2)
            for k,code in enumerate(c for c in LOC if c.startswith(rack+'-')):
                b=self.button(g,code[len(rack)+1:],lambda c=code:self.pick(c),k//4,k%4); self.cells[code]=b
        self.plot=QtInteractor(self); self.views.addWidget(self.plot.interactor); self.plot.set_background('#18232e')
        self.plot.add_mesh(pv.Plane(center=(8,5,0),i_size=24,j_size=18),color='#304050',pickable=False)
        for code,(pos,size) in LOC.items():
            self.actors[code]=self.plot.add_mesh(pv.Cube(center=pos,x_length=size[0],y_length=size[1],z_length=size[2]),color='#627b90',show_edges=True,edge_color='#34485a',pickable=False)
        for rack in sorted({c.split('-')[0] for c in LOC}):
            pts=[v[0] for c,v in LOC.items() if c.startswith(rack+'-')]; xs,ys,zs=zip(*pts); h=max(zs)+.6
            for x in (min(xs)-.6,max(xs)+.6):
                for y in (min(ys)-.55,max(ys)+.55):
                    self.plot.add_mesh(pv.Cube(center=(x,y,h/2),x_length=.09,y_length=.09,z_length=h),color='#a1afbc',pickable=False)
            self.plot.add_point_labels([[(min(xs)+max(xs))/2,(min(ys)+max(ys))/2,h+.2]],[rack],show_points=False,shape=None,text_color='white',font_size=16)
        self.plot.add_axes(); self.views.setCurrentIndex(1); self.reset_camera()
        photo=QWidget(); pl=QVBoxLayout(photo); self.photo=QLabel('Photo du rayonnage'); self.photo.setAlignment(Qt.AlignmentFlag.AlignCenter); pl.addWidget(self.photo,1); self.button(pl,'Charger photo',self.load_photo); self.views.addWidget(photo)
        panel=QFrame(); panel.setObjectName('panel'); panel.setMinimumWidth(280); panel.setMaximumWidth(350); details=QVBoxLayout(panel); main.addWidget(panel,1)
        details.addWidget(QLabel('FICHE ARTICLE')); self.detail=QLabel('Selectionnez une reference'); self.detail.setWordWrap(True); self.detail.setTextFormat(Qt.TextFormat.PlainText); self.detail.setStyleSheet('font-size:17px;'); details.addWidget(self.detail)
        self.addresses=QListWidget(); details.addWidget(self.addresses,1); self.button(details,'Centrer emplacement',self.focus)
        stock=QWidget(); sl=QVBoxLayout(stock); self.table=QTableWidget(0,5); self.table.setHorizontalHeaderLabels(['REF','DESCRIPTION','COLOR','QTE','EMPLACEMENT']); self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch); self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); sl.addWidget(self.table); self.pages.addWidget(stock)
        self.search.textChanged.connect(self.find); self.results.itemClicked.connect(lambda item:self.select(*item.data(Qt.ItemDataRole.UserRole))); self.addresses.itemClicked.connect(lambda item:self.select(*item.data(Qt.ItemDataRole.UserRole))); self.table.cellDoubleClicked.connect(lambda r,c:self.select(self.records[r][0],self.records[r][4])); self.refresh()
    def button(self,layout,title,fn,*position):
        b=QPushButton(title); b.clicked.connect(lambda checked=False:fn()); layout.addWidget(b,*position); return b
    def refresh(self):
        self.records=self.db.execute('SELECT * FROM stock ORDER BY reference,location').fetchall(); self.table.setRowCount(len(self.records))
        for i,row in enumerate(self.records):
            for j,v in enumerate(row): self.table.setItem(i,j,QTableWidgetItem('' if v is None else str(v)))
        self.statusBar().showMessage(f'{len(LOC)} emplacements indicatifs | {len(self.records)} lignes stock')
        self.find(self.search.text())
    def find(self,text):
        q=norm(text); self.results.clear(); self.results.setVisible(bool(q))
        if not q:return
        matches={}
        for ref,desc,color,qty,loc in self.records:
            key=norm(ref); score=100 if q==key else 95 if q in key else fuzz.ratio(q,key) if len(q)>=3 else 0
            if q in norm(desc) or q in norm(color):score=max(score,85)
            if score>=65:matches[ref]=max(score,matches.get(ref,0))
        for ref,score in sorted(matches.items(),key=lambda x:(-x[1],x[0]))[:20]:
            item=QListWidgetItem(f'{ref}  |  Similarite {score:.0f}%'); item.setData(Qt.ItemDataRole.UserRole,(ref,None)); self.results.addItem(item)
    def select(self,ref,loc=None):
        rows=[r for r in self.records if r[0]==ref]
        if not rows:return
        row=next((r for r in rows if r[4]==loc),rows[0]); self.active=row[4]; self.selected={r[4] for r in rows}; self.addresses.clear()
        for r in rows:
            item=QListWidgetItem(r[4] or 'Sans emplacement'); item.setData(Qt.ItemDataRole.UserRole,(ref,r[4])); self.addresses.addItem(item)
        self.detail.setText(f'{ref}\n\nDescription : {row[1] or "Non renseignee"}\nCouleur : {row[2] or "Non renseignee"}\nQuantite : {row[3] if row[3] is not None else "Inconnue"}\n\nEmplacement : {row[4] or "Non attribue"}')
        self.results.hide(); self.pages.setCurrentIndex(0); self.highlight(); self.focus()
    def highlight(self):
        for c,a in self.actors.items():a.prop.color='#38e6a0' if c in self.selected else '#627b90'
        for c,b in self.cells.items():b.setStyleSheet('background:#167c58;' if c in self.selected else '')
        self.plot.render()
    def pick(self,code):
        rows=[r for r in self.records if r[4]==code]
        if len(rows)==1:self.select(rows[0][0],code)
        else:
            self.active=code; self.selected={code}; self.highlight(); self.detail.setText(code+'\n'+('Aucun article' if not rows else 'Articles dans ce casier')); self.addresses.clear()
            for r in rows:
                item=QListWidgetItem(r[0]); item.setData(Qt.ItemDataRole.UserRole,(r[0],code)); self.addresses.addItem(item)
    def focus(self):
        if self.active in LOC:
            x,y,z=LOC[self.active][0]; self.plot.camera_position=[(x+5,y-7,z+4),(x,y,z),(0,0,1)]; self.plot.render()
    def reset_camera(self):
        self.plot.view_isometric(); self.plot.reset_camera(); self.plot.render()
    def load_photo(self):
        path,_=QFileDialog.getOpenFileName(self,'Photo','','Images (*.png *.jpg *.jpeg)')
        if path:self.photo.setPixmap(QPixmap(path).scaled(850,600,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
    def import_excel(self):
        path,_=QFileDialog.getOpenFileName(self,'Importer Excel','','Excel (*.xlsx)')
        if not path:return
        try:
            book=load_workbook(path,read_only=True,data_only=True)
            try:
                sheet=next((book[n] for n in ('SAISIE_STOCK','STOCK') if n in book.sheetnames),book.active); it=sheet.values; headers={norm(v):i for i,v in enumerate(next(it)) if v is not None}
                def get(row,*names):
                    return next((row[headers[n]] for n in names if n in headers),None)
                if not {'REF','REFERENCE'} & headers.keys():raise ValueError('Colonne REF manquante')
                data=[]; seen=set()
                for i,row in enumerate(it,2):
                    ref=str(get(row,'REF','REFERENCE') or '').strip().upper()
                    if not ref:continue
                    loc=str(get(row,'EMPLACEMENT','LOCATION','ADRESSE') or '').strip().upper()
                    if loc and loc not in LOC:raise ValueError(f'Ligne {i}: emplacement inconnu {loc}')
                    q=get(row,'QTE','QUANTITE','QUANTITY'); q=None if q in (None,'') else float(str(q).replace(',','.'))
                    if q is not None and (not math.isfinite(q) or q<0):raise ValueError(f'Ligne {i}: quantite invalide')
                    if (ref,loc) in seen:raise ValueError(f'Ligne {i}: doublon {ref} / {loc}')
                    seen.add((ref,loc)); data.append((ref,str(get(row,'DESCRIPTION','DESIGNATION') or ''),str(get(row,'COLOR','COULEUR') or ''),q,loc))
            finally:book.close()
            if QMessageBox.question(self,'Confirmer import',f'{len(data)} lignes. Les references/emplacements existants seront actualises. Continuer ?')!=QMessageBox.StandardButton.Yes:return
            with self.db:self.db.executemany('INSERT OR REPLACE INTO stock VALUES (?,?,?,?,?)',data)
            self.refresh()
        except Exception as e:QMessageBox.warning(self,'Erreur import',str(e))
    def demo(self):
        if QMessageBox.question(self,'Demo','Ajouter trois lignes fictives identifiees DEMO ?')!=QMessageBox.StandardButton.Yes:return
        with self.db:self.db.executemany('INSERT OR IGNORE INTO stock VALUES (?,?,?,?,?)',[('DEMO-N5231','Joint fictif','Noir',120,'A1-N01-AG'),('DEMO-N256','Accessoire fictif','Gris',50,'A4-N02-AD'),('DEMO-ALU01','Profile fictif','Argent',20,'B1-T01-N01-G')])
        self.refresh()
    def closeEvent(self,event):
        self.plot.close(); self.db.close(); super().closeEvent(event)

if __name__=='__main__':
    app=QApplication(sys.argv); app.setStyle('Fusion'); app.setStyleSheet(STYLE); window=Warehouse(); window.show(); sys.exit(app.exec())
