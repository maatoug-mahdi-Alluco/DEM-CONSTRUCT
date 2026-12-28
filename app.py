from pathlib import Path
import re, unicodedata, io
import pandas as pd
import plotly.graph_objects as go
from openpyxl import load_workbook
from rapidfuzz import fuzz
import streamlit as st

ROOT = Path(__file__).resolve().parent
COLS = ['Adresse','Référence','Description','Couleur','Quantité','Famille','Statut']
COLORS = {'Joints':'#367d89','Cadron':'#bd9564','Profilés aluminium':'#8195a9'}
def norm(s):
    return re.sub('[^A-Z0-9]','',unicodedata.normalize('NFKD',str(s or '')).encode('ascii','ignore').decode().upper())
def geometry():
    d={}
    for i in range(1,8):
        for n in range(1,5):
            for side in ['AG','AD','RG','RD']:
                d[f'A{i}-N{n:02d}-{side}']=(f'A{i}', 'Joints' if i<=3 else 'Cadron', 12+(1.05 if side.endswith('D') else 0), (i-1)*2.1+(0.7 if side.startswith('R') else 0), n*.65, 1,.65,.38)
    for i in range(1,4):
        for b in range(1,6):
            for n in range(1,7):
                for side in ['G','D']:
                    d[f'B{i}.{b}-N{n:02d}-{side}']=(f'B{i}', 'Profilés aluminium', (i-1)*3.4+(1 if side=='D' else 0), (b-1)*3, n*.55,.85,2.7,.25)
    return d
G=geometry()
def blank():
    return pd.DataFrame([[a,'','','',None,g[1],'À renseigner'] for a,g in G.items()],columns=COLS)
def read_stock(source):
    w=load_workbook(source,read_only=True,data_only=True); records=[]; errors=[]
    try:
        sheets=[s for s in w if norm(s.title)!='GUIDE']
        for s in sheets:
            header=None
            for num,row in enumerate(s.values,1):
                if header is None:
                    h={norm(v):i for i,v in enumerate(row) if v is not None}
                    if any(k in h for k in ['ADRESSE','EMPLACEMENT','LOCATION']) and any(k in h for k in ['REF','REFERENCE']): header=h
                    continue
                def get(*keys):
                    return next((row[header[k]] for k in keys if k in header and header[k]<len(row)),None)
                a=str(get('ADRESSE','EMPLACEMENT','LOCATION') or '').strip().upper()
                a=re.sub(r'^(B[123])-T0?([1-5])-',r'\1.\2-',a)
                ref=str(get('REF','REFERENCE') or '').strip()
                if not a and not ref: continue
                if a not in G: errors.append(f'{s.title}, ligne {num}: adresse inconnue {a}'); continue
                q=get('QTE','QUANTITE','QUANTITY')
                if q not in (None,''):
                    try:
                        q=float(str(q).replace(',','.'))
                        if not (0<=q<float('inf')): raise ValueError()
                    except (ValueError,TypeError): errors.append(f'{s.title}, ligne {num}: quantité invalide'); continue
                else: q=None
                status=str(get('STATUTEMPLACEMENT','STATUT') or '')
                if norm(ref)=='VIDE': ref=''; status='VIDE'
                records.append([a,ref,str(get('DESCRIPTION','DESIGNATION') or ''),str(get('COLOR','COULEUR') or ''),q,G[a][1], 'Renseigné' if ref else status or 'À renseigner'])
    finally: w.close()
    if errors: raise ValueError('\n'.join(errors[:20]))
    if not records: raise ValueError('Aucune ligne avec adresse reconnue.')
    df=pd.DataFrame(records,columns=COLS)
    return pd.concat([df,blank()[~blank().Adresse.isin(df.Adresse)]],ignore_index=True)
def suggestions(df,q):
    q=norm(q); refs=sorted(set(df['Référence'])-{''})
    if not q: return []
    scores=[]
    for r in refs:
        k=norm(r); score=100 if q==k else 95 if q in k else fuzz.ratio(q,k) if len(q)>=3 else 0
        if score>=65: scores.append((score,r))
    return [r for _,r in sorted(scores,key=lambda t:(-t[0],t[1]))[:25]]
def mesh(fig,boxes,color,name,opacity=1):
    x=[];y=[];z=[];ii=[];jj=[];kk=[]
    faces=[(0,1,2),(0,2,3),(4,6,5),(4,7,6),(0,4,5),(0,5,1),(1,5,6),(1,6,2),(2,6,7),(2,7,3),(3,7,4),(3,4,0)]
    for a,b,c,w,h,t in boxes:
        o=len(x)
        for dx,dy,dz in [(-1,-1,-1),(1,-1,-1),(1,1,-1),(-1,1,-1),(-1,-1,1),(1,-1,1),(1,1,1),(-1,1,1)]: x.append(a+dx*w/2);y.append(b+dy*h/2);z.append(c+dz*t/2)
        for i,j,k in faces: ii.append(o+i);jj.append(o+j);kk.append(o+k)
    if x: fig.add_trace(go.Mesh3d(x=x,y=y,z=z,i=ii,j=jj,k=kk,color=color,opacity=opacity,name=name,hoverinfo='skip',flatshading=True,lighting=dict(ambient=.65,diffuse=.8,specular=.25)))
def scene(selected,df):
    fig=go.Figure(); frames=[]; shelves=[]; groups={k:[] for k in COLORS}; lit=[]
    occupied=set(df.loc[df['Référence']!='','Adresse'])
    for a,(r,f,x,y,z,w,h,t) in G.items():
        shelves.append((x,y,z-.23,w,h,.07))
        if a in occupied: groups[f].append((x,y,z,w*.83,h*.83,t*.7))
        if a in selected: lit.append((x,y,z,w,h,t))
    for r in sorted({g[0] for g in G.values()}):
        v=[g for g in G.values() if g[0]==r]; xs=[g[2] for g in v];ys=[g[3] for g in v]; height=max(g[4] for g in v)+.35
        for x in (min(xs)-.48,max(xs)+.48):
            for y in (min(ys)-.35,max(ys)+.35): frames.append((x,y,height/2,.09,.09,height))
        fig.add_trace(go.Scatter3d(x=[sum(xs)/len(xs)],y=[min(ys)],z=[height+.2],mode='text',text=[r],textfont=dict(size=13,color='#18313c'),showlegend=False,hoverinfo='skip'))
    mesh(fig,[(7,6.5,-.12,17,17,.2)],'#d4dadd','Sol');mesh(fig,shelves,'#a4adb3','Tablettes');mesh(fig,frames,'#386780','Structures')
    for f,b in groups.items(): mesh(fig,b,COLORS[f],f)
    mesh(fig,lit,'#00ed91','Localisé',.85)
    if selected:
        v=[(a,G[a]) for a in selected];fig.add_trace(go.Scatter3d(x=[g[2] for a,g in v],y=[g[3] for a,g in v],z=[g[4]+.3 for a,g in v],text=[a for a,g in v],mode='text',textfont=dict(color='#006a43',size=12),showlegend=False))
    fig.update_layout(height=650,margin=dict(l=0,r=0,t=0,b=0),showlegend=False,scene=dict(xaxis=dict(visible=False),yaxis=dict(visible=False),zaxis=dict(visible=False),aspectmode='data',camera=dict(eye=dict(x=1.5,y=-1.8,z=1.2))),paper_bgcolor='#f2f5f5')
    return fig
def plan(selected):
    fig=go.Figure()
    for r in sorted({g[0] for g in G.values()}):
        v=[g for g in G.values() if g[0]==r]; xs=[g[2] for g in v];ys=[g[3] for g in v]
        if r.startswith('B'):
            blocks=[(min(xs)-.5,max(xs)+.5,(b-1)*3-1.35,(b-1)*3+1.35,f'{r}.{b}') for b in range(1,6)]
        else: blocks=[(min(xs)-.5,max(xs)+.5,min(ys)-.35,max(ys)+.35,r)]
        for x0,x1,y0,y1,label in blocks:
            hit=any(a.startswith(label+'-') for a in selected)
            fig.add_shape(type='rect',x0=x0,x1=x1,y0=y0,y1=y1,fillcolor='#16d995' if hit else COLORS[v[0][1]],line_color='#ffffff')
            fig.add_annotation(x=(x0+x1)/2,y=(y0+y1)/2,text=label,showarrow=False,font=dict(color='white'))
    fig.update_layout(height=650,margin=dict(l=5,r=5,t=5,b=5),xaxis=dict(visible=False,range=[-2,16]),yaxis=dict(visible=False,range=[-2,15],scaleanchor='x'),paper_bgcolor='#f2f5f5',plot_bgcolor='#f2f5f5');return fig

def main():
    st.set_page_config(page_title='DEM CONSTRUCT | Stock Studio',layout='wide')
    st.markdown('''<style>[data-testid="stSidebar"]{background:#142832;}[data-testid="stSidebar"] *{color:#edf5f4!important}.stApp{background:#f2f5f4;color:#18313c}[data-testid="stMetric"]{background:white;border:1px solid #dce5e2;border-radius:12px;padding:15px} .block-container{padding-top:2rem} h1,h2,h3{color:#18313c}</style>''',unsafe_allow_html=True)
    if 'stock' not in st.session_state:
        p=ROOT/'DEM_Stock_Modele_a_completer.xlsx'
        try: st.session_state.stock=read_stock(p) if p.exists() else blank()
        except Exception as e: st.session_state.stock=blank();st.warning(str(e))
    with st.sidebar:
        if (ROOT/'logo.png').exists(): st.image(str(ROOT/'logo.png'))
        else: st.title('DEM CONSTRUCT / ALLUCO')
        st.caption('S T O C K   S T U D I O')
        page=st.radio('Votre magasin',['Cartographie','Stock'])
        st.divider();st.write('Joints · A1–A3 · 48');st.write('Cadron · A4–A7 · 64');st.write('Profilés aluminium · B1–B3 · 180')
        up=st.file_uploader('Importer Excel',type=['xlsx'])
        if st.button('Valider import',disabled=up is None):
            try: st.session_state.stock=read_stock(io.BytesIO(up.getvalue()));st.success('Import terminé')
            except Exception as e: st.error(str(e))
        buf=io.BytesIO();st.session_state.stock.to_excel(buf,index=False,engine='openpyxl');st.download_button('Sauvegarder Excel',buf.getvalue(),'stock.xlsx')
    df=st.session_state.stock
    if page=='Stock':
        st.title('Stock');st.caption('Modifiez les informations puis sauvegardez le fichier Excel.')
        edited=st.data_editor(df,key='editor',disabled=['Adresse','Famille'],hide_index=True,use_container_width=True)
        if st.button('Enregistrer les modifications'):
            edited['Référence']=edited['Référence'].fillna('').astype(str);st.session_state.stock=edited;st.success('Modifications enregistrées dans la session. Téléchargez la sauvegarde.');st.rerun()
        return
    st.title('Cartographie du magasin');st.caption('Recherchez une référence. Son emplacement s’éclaire et ses informations apparaissent.')
    q=st.text_input('Recherche intelligente',placeholder='Ex. n5231')
    refs=suggestions(df,q); ref=st.selectbox('Références proposées',refs,index=None,placeholder='Choisir la référence') if refs else None
    if q and not refs: st.info('Aucune référence proche trouvée.')
    found=df[df['Référence']==ref] if ref else df.iloc[:0]; selected=set(found.Adresse)
    occupied=set(df.loc[df['Référence']!='','Adresse']); empty=set(df.loc[df.Statut.str.upper()=='VIDE','Adresse'])-occupied
    for c,(label,value) in zip(st.columns(4),[('Emplacements',292),('Avec références',len(occupied)),('À renseigner',292-len(occupied)-len(empty)),('Marqués VIDE',len(empty))]): c.metric(label,value)
    left,right=st.columns([3,1]);
    with left:
        view=st.radio('Visualisation',['Vue 2D','Plan 3D','Vue réelle'],index=1,horizontal=True)
        if view=='Vue 2D': st.plotly_chart(plan(selected),use_container_width=True)
        elif view=='Plan 3D': st.plotly_chart(scene(selected,df),use_container_width=True)
        else:
            photo=st.file_uploader('Photo réelle du rayonnage',type=['png','jpg','jpeg','webp']);
            if photo: st.image(photo,use_container_width=True)
            else: st.info('Ajoutez une photo du rayonnage.')
        st.caption('Géométrie indicative, non à l’échelle. Les objets ne représentent pas les quantités.')
    with right:
        st.subheader('Fiche de recherche')
        if ref:
            st.header(ref); address=st.selectbox('Où le trouver',sorted(selected)); rows=found[found.Adresse==address]
            for _,row in rows.iterrows():
                for k in ['Description','Couleur','Quantité','Famille','Adresse']:
                    val=row[k];st.write(f'**{k}** : '+('À renseigner' if pd.isna(val) or val=='' else str(val)))
        else: st.info('Sélectionnez une référence pour afficher sa fiche.')
    st.caption('Données de session : exportez Excel avant de fermer. Aucun stockage cloud permanent configuré.')
if __name__=='__main__': main()
