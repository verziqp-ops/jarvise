"""Bounded local recovery; never an authorization or an input executor."""
from PIL import ImageChops, ImageStat
from dataclasses import dataclass

@dataclass(frozen=True)
class ActionReceipt:
    # True only when an editor readback verified the requested insertion.
    # A posted event alone is not a verified result.
    text_verified:bool=False

def observed_change(before,after,pos):
    if before.size!=after.size:return 'geometry_changed'
    a,patch_a=fingerprint(before,pos)
    b,patch_b=fingerprint(after,pos)
    if not similar(patch_a,patch_b,threshold=2):return 'target_region_changed'
    if not similar(a,b,threshold=3):return 'screen_changed'
    return 'no_visible_change'

class StaleTarget(ValueError):
    """The approved screenshot is stale, detected before any input was sent."""

def similar(a,b,threshold=8):
    if a.size!=b.size:return False
    return max(ImageStat.Stat(ImageChops.difference(a,b)).mean)<=threshold

def fingerprint(image,pos):
    x,y=pos
    return (image.convert('RGB').resize((160,90)),
            image.crop((x-32,y-24,x+32,y+24)).convert('RGB'))

class Recovery:
    def __init__(self):
        self.attempts=[]
        self.notes=[]
        self.stale_count=0
        self.max_stale=2
        self.max_actions=8

    def note(self,text):
        self.notes=(self.notes+[text[:240]])[-8:]

    def repeated(self,op,pos,image):
        screen,patch=fingerprint(image,pos)
        return any(old_op==op and max(abs(x-y) for x,y in zip(old_pos,pos))<=16
                   and similar(screen,old_screen) and similar(patch,old_patch)
                   for old_op,old_pos,old_screen,old_patch in self.attempts)

    def record(self,op,pos,image):
        screen,patch=fingerprint(image,pos)
        self.attempts.append((op,pos,screen,patch))

    def stale(self):
        self.stale_count+=1
        self.note('Target changed before input. No action was sent. Re-read the fresh screen and choose a new target.')
        return self.stale_count<=self.max_stale
