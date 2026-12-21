"""Lightweight frame-change map and bounded adaptive full-frame detail.
Coordinates remain relative to the entire current screenshot. Region hints
never become action coordinates or replace fresh target verification.
"""
import json
from PIL import Image,ImageChops
from freefall.capture import downscale,encode_jpeg
from rust_core import tile_counts

GRID=(8,6)
SAMPLE=(320,180)

class AdaptiveVision:
    def __init__(self):
        self.previous=None
        self.size=None
        self.regions=()
        self.scene='initial'
        self.encoded={}

    def update(self,image,reset=False):
        small=image.convert('RGB').resize(SAMPLE,Image.Resampling.BILINEAR)
        self.encoded.clear()
        self.regions=()
        if reset or self.previous is None or self.size!=image.size:
            self.scene='new_scene'
        else:
            native=tile_counts(self.previous,small)
            diff=ImageChops.difference(self.previous,small) if native is None else None
            tiles=[]
            cols,rows=GRID
            w,h=SAMPLE
            for y in range(rows):
                for x in range(cols):
                    box=(x*w//cols,y*h//rows,(x+1)*w//cols,(y+1)*h//rows)
                    if native is not None:
                        fraction=native[y*cols+x]/((box[2]-box[0])*(box[3]-box[1]))
                    else:
                        tile=diff.crop(box)
                        r,g,b=tile.split()
                        hist=ImageChops.lighter(ImageChops.lighter(r,g),b).histogram()
                        fraction=sum(hist[25:])/(tile.width*tile.height)
                    if fraction>=.015:
                        tiles.append((fraction,x,y))
            self.scene='local_changes' if tiles else 'mostly_unchanged'
            if len(tiles)>GRID[0]*GRID[1]//2:
                self.scene='widespread_changes'
            elif tiles:
                self.regions=tuple((x*1000//cols,y*1000//rows,(x+1)*1000//cols,(y+1)*1000//rows)
                    for _,x,y in sorted(tiles,reverse=True)[:6])
        self.previous=small
        self.size=image.size

    def detail(self,rows,attempt):
        if attempt>0:return 1536
        points=[]
        for row in rows[:40]:
            try:
                x,y=row['point']
                if 0<=x<self.size[0] and 0<=y<self.size[1]:points.append((x,y))
            except (KeyError,ValueError,TypeError):continue
        # Closely spaced controls benefit from a larger overview; do not
        # reduce an unknown or crowded interface simply because it is static.
        crowded=len(points)>=16 or any(max(abs(a-c),abs(b-d))<max(24,min(self.size)*.035)
            for i,(a,b) in enumerate(points) for c,d in points[i+1:])
        if crowded:return 1280
        if self.scene=='mostly_unchanged' and 3<=len(points)<=12:return 768
        return 1024

    def overview(self,image,baseline,rows,attempt):
        if image.size!=self.size:return baseline
        detail=min(max(image.size),self.detail(rows,attempt))
        if detail==min(max(image.size),1024):return baseline
        if detail not in self.encoded:
            # Only current-frame bytes, bounded by the three detail levels.
            self.encoded[detail]=encode_jpeg(downscale(image,detail),94 if detail>1024 else 90)
        return self.encoded[detail]

    def hint(self):
        return json.dumps({'scene':self.scene,'changed_regions_grid_0_1000':self.regions},
            separators=(',',':'))
