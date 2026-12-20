"""Validation for window-local text."""
def text_ok(text,multiline=False):
    return isinstance(text,str) and 1<=len(text)<=400 and all(c.isprintable() or (multiline and c=='\n') for c in text)
