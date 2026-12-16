"""Tidying USGS gauge names for figure labels.

USGS names look like "Mill Brook near Paupack, PA" or "TENMILE RIVER AT TUSTEN NY".
"""
import re

_STATES = ("AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY "
           "NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY PR").split()
_SMALL = {"at", "near", "above", "below", "and", "of", "the", "nr", "abv", "blw"}


def gauge_name(name):
    """'TENMILE RIVER AT TUSTEN NY' -> 'Tenmile River at Tusten'; 'Mill Brook near Paupack, PA' -> 'Mill Brook near Paupack'."""
    name = re.sub(r",?\s+(?:%s)\.?$" % "|".join(_STATES), "", name.strip())
    if name.isupper():
        name = " ".join(w.lower() if w.lower() in _SMALL and i else w.capitalize()
                        for i, w in enumerate(name.split()))
    return name


def short_gauge(name):
    """A shorter label: 'West Branch Lackawaxen River near Aldenville, PA' -> 'W Br Lackawaxen R near Aldenville'."""
    return (gauge_name(name).replace("West Branch", "W Br").replace("East Branch", "E Br")
            .replace("North Branch", "N Br").replace("South Branch", "S Br").replace("Middle Branch", "M Br")
            .replace(" River", " R"))


def stream_part(name):
    """Just the stream: 'Lackawaxen R' from 'Lackawaxen River at Hawley, PA'."""
    return re.split(r" (?:near|at|above|below) ", short_gauge(name))[0]


def two_lines(name):
    """Break a gauge name after its 'at' / 'near': 'Mill Creek at\\nMountainhome'."""
    m = re.search(r" (at|near|above|below) ", name)
    return name if not m else name[:m.end() - 1] + "\n" + name[m.end():]
