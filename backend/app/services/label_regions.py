"""Local image geometry and conservative packaging regions, without training."""
from dataclasses import dataclass
import re

import cv2
import numpy as np
from PIL import Image


INGREDIENT_START=re.compile(r'^\s*[●•·-]?\s*(?:配料表|配料|成分)(?!表|含量)\s*(?:[:：\s]|$)')
METADATA=re.compile(r'营养成分|NRV|每100|项目|生产商|生产厂|生产地址|厂名|厂址|厂家|制造商|经销商|委托|受托|地址|电话|产地|执行标准|产品标准|食品生产|保质期|储存|贮存|储藏|保存方法|食用方法|致敏|过敏|此生产线|该生产线|温馨提示|请勿',re.I)
MACROS=re.compile(r'能量|热量|蛋白质|碳水化合物|脂肪|膳食纤维|^钠|sodium|^Na(?=\s|[:：\d]|$)',re.I)


@dataclass
class OCRCell:
    text: str
    confidence: float
    box: list

    @property
    def bounds(self):
        return [min(p[0] for p in self.box),min(p[1] for p in self.box),max(p[0] for p in self.box),max(p[1] for p in self.box)]


def reading_lines(cells):
    rows=[]
    for c in sorted(cells,key=lambda c:c.bounds[1]):
        x,y,right,bottom=c.bounds;center=(y+bottom)/2
        row=next((r for r in rows if abs(r[0]-center)<max(8,(bottom-y)*.5)),None)
        if row is None:rows.append([center,[c]])
        else:row[1].append(c)
    return [(' '.join(c.text for c in sorted(row,key=lambda c:c.bounds[0])),min(c.confidence for c in row)) for _,row in sorted(rows)]


def prepare(image):
    # Existing OpenCV dependency from RapidOCR; mild enhancement preserves thin glyphs.
    gray=cv2.cvtColor(np.asarray(image),cv2.COLOR_RGB2GRAY)
    gray=cv2.bilateralFilter(gray,3,20,20)
    enhanced=cv2.createCLAHE(clipLimit=1.6,tileGridSize=(8,8)).apply(gray)
    return Image.fromarray(cv2.cvtColor(enhanced,cv2.COLOR_GRAY2RGB))


def orientation_score(cells):
    anchors=[c for c in cells if '营养成分表' in c.text]
    nutrients=[c for c in cells if MACROS.search(c.text)]
    horizontal=sum(c.confidence for c in cells if c.bounds[2]-c.bounds[0]>1.2*(c.bounds[3]-c.bounds[1]))
    structure=sum(1 for a in anchors for c in nutrients if c.bounds[1]>a.bounds[1])
    # OCR can recognize upside-down glyphs; confidence alone must not reverse
    # the ingredient order. An upright row begins with its explicit heading.
    ingredient_order=sum(5+min(len(text),100)*.05 for text,_ in reading_lines(cells) if INGREDIENT_START.search(text))
    return sum(3*c.confidence for c in nutrients)+sum(5*c.confidence for c in anchors)+horizontal+structure*2+ingredient_order


def orient(image, provider):
    enhanced=prepare(image);best=None
    # ponytail: four bounded orientations, no learned page-layout model.
    for angle in (0,90,180,270):
        candidate=enhanced.rotate(angle,expand=True) if angle else enhanced
        cells=provider.recognize(candidate)
        score=orientation_score(cells)
        if best is None or score>best[0]:best=(score,candidate,cells,angle)
    _,image,cells,angle=best
    return image,cells,['exif_orientation','denoise','contrast_enhancement',f'rotation_{angle}']


def contains(bounds, cell, margin=3):
    x,y,right,bottom=cell.bounds;cx=(x+right)/2;cy=(y+bottom)/2
    return bounds[0]-margin<=cx<=bounds[2]+margin and bounds[1]-margin<=cy<=bounds[3]+margin


def table_quad(image,cells):
    anchors=[c for c in cells if '营养成分表' in c.text]
    nutrients=[c for c in cells if MACROS.search(c.text)]
    if not anchors or len(nutrients)<3:return None
    gray=cv2.cvtColor(np.asarray(image),cv2.COLOR_RGB2GRAY)
    threshold=cv2.adaptiveThreshold(gray,255,cv2.ADAPTIVE_THRESH_GAUSSIAN_C,cv2.THRESH_BINARY_INV,31,12)
    threshold=cv2.morphologyEx(threshold,cv2.MORPH_CLOSE,np.ones((5,5),np.uint8))
    contours,_=cv2.findContours(threshold,cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)
    candidates=[]
    for contour in contours:
        area=cv2.contourArea(contour)
        if area<image.width*image.height*.025 or area>image.width*image.height*.8:continue
        poly=cv2.approxPolyDP(contour,.02*cv2.arcLength(contour,True),True)
        if len(poly)!=4 or not cv2.isContourConvex(poly):continue
        points=poly.reshape(4,2).astype(np.float32)
        bounds=[float(points[:,0].min()),float(points[:,1].min()),float(points[:,0].max()),float(points[:,1].max())]
        if any(contains(bounds,a) for a in anchors) and sum(contains(bounds,c) for c in nutrients)>=3:
            candidates.append((area,points,bounds))
    return min(candidates,key=lambda item:item[0]) if candidates else None


def table_crop(image,quad):
    _,points,bounds=quad
    ordered=np.zeros((4,2),dtype=np.float32)
    sums=points.sum(axis=1);diff=np.diff(points,axis=1).reshape(-1)
    ordered[0]=points[sums.argmin()];ordered[2]=points[sums.argmax()]
    ordered[1]=points[diff.argmin()];ordered[3]=points[diff.argmax()]
    width=int(max(np.linalg.norm(ordered[1]-ordered[0]),np.linalg.norm(ordered[2]-ordered[3])))
    height=int(max(np.linalg.norm(ordered[3]-ordered[0]),np.linalg.norm(ordered[2]-ordered[1])))
    if min(width,height)<40:return None
    transform=cv2.getPerspectiveTransform(ordered,np.array([[0,0],[width-1,0],[width-1,height-1],[0,height-1]],np.float32))
    warped=cv2.warpPerspective(np.asarray(image),transform,(width,height),borderValue=(255,255,255))
    return Image.fromarray(cv2.copyMakeBorder(warped,12,12,12,12,cv2.BORDER_CONSTANT,value=(255,255,255))),bounds


def split_regions(image,cells,provider):
    quad=table_quad(image,cells);steps=[];nutrition=[];nutrition_bounds=None
    if quad:
        cropped=table_crop(image,quad)
        if cropped:
            crop,nutrition_bounds=cropped
            nutrition=reading_lines(provider.recognize(crop));steps=['nutrition_crop','table_perspective_correction']
    if not nutrition:
        labels=[c for c in cells if MACROS.search(c.text)]
        anchors=[c for c in cells if '营养成分' in c.text or re.search(r'每\s*100',c.text)]
        if anchors and labels:
            left=min(c.bounds[0] for c in labels)
            # Bound the table column, rather than merging every cell at the same Y.
            nearby=[c for c in cells if c.bounds[0]>=left-20 and any(abs(c.bounds[1]-n.bounds[1])<max(20,n.bounds[3]-n.bounds[1]) for n in labels)]
            right=max(c.bounds[2] for c in anchors+labels)
            value_cells=[c for c in nearby if re.fullmatch(r'[\d.]+\s*(?:kJ|kcal|g|mg|%|％)',c.text,re.I) and c.bounds[0]<right+image.width*.22]
            selected=anchors+labels+value_cells
            nutrition_bounds=[min(c.bounds[0] for c in selected),min(c.bounds[1] for c in selected),max(c.bounds[2] for c in selected),max(c.bounds[3] for c in selected)]
            nutrition=reading_lines([c for c in cells if contains(nutrition_bounds,c) and not METADATA.search(c.text.replace('营养成分表','').replace('每100g','').replace('每100ml','').replace('NRV%','').replace('项目',''))])
            steps=['nutrition_geometry_crop']
    ingredient_cells=[];starts=[c for c in cells if INGREDIENT_START.search(c.text)]
    if starts:
        start=min(starts,key=lambda c:c.bounds[1]);x,y,right,bottom=start.bounds
        column_right=image.width
        neighbors=[c.bounds[0] for c in cells if c.bounds[0]>right+30 and abs(c.bounds[1]-y)<max(30,bottom-y)*2 and METADATA.search(c.text)]
        if neighbors:column_right=min(neighbors)-8
        if nutrition_bounds and nutrition_bounds[0]>right:column_right=min(column_right,nutrition_bounds[0]-8)
        candidates=sorted([c for c in cells if c.bounds[1]>=y-8 and c.bounds[0]>=x-35 and c.bounds[0]<column_right
                           and not (nutrition_bounds and contains(nutrition_bounds,c))],key=lambda c:(c.bounds[1],c.bounds[0]))
        for c in candidates:
            if c is not start and METADATA.search(c.text):break
            ingredient_cells.append(c)
    ingredients=reading_lines(ingredient_cells)
    others=[c for c in cells if c not in ingredient_cells and not (nutrition_bounds and contains(nutrition_bounds,c))]
    info=[]
    for kind,lines,bounds in [('nutrition',nutrition,nutrition_bounds),('ingredients',ingredients,None),('other',reading_lines(others),None)]:
        if lines:info.append({'kind':kind,'text':'\n'.join(t for t,_ in lines)[:6000],'bounds':bounds,
            'confidence':min(s for _,s in lines)})
    return nutrition,ingredients,reading_lines(others),info,steps
