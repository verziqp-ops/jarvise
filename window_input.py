"""Validation for window-local text."""
def text_ok(text,multiline=False):
    return isinstance(text,str) and 1<=len(text)<=400 and all(c.isprintable() or (multiline and c=='\n') for c in text)

EDIT_KEYS={'left':0x25,'up':0x26,'right':0x27,'down':0x28,'home':0x24,'end':0x23,'delete':0x08}
def edit_key_line(key):return 'backspace' if key=='delete' else key
