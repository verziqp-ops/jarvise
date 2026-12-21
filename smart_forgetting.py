"""Soft forgetting: rank eligible history without inventing or erasing facts."""
from datetime import datetime,timezone
import math

def age_days(stamp,now):
    try:
        date=datetime.fromisoformat(stamp.replace('Z','+00:00'))
        if date.tzinfo is None:date=date.replace(tzinfo=timezone.utc)
        return max(0,(now-date).total_seconds()/86400)
    except (ValueError,TypeError,AttributeError):return 30

def score_history(query,text,stamp,relevance,now):
    age=age_days(stamp,now)
    # Recent context fades, but an explicit relevant query can recover old items.
    return relevance(query,text)*4+math.exp(-age/7)*0.35

def rank_history(rows,query,relevance,now=None):
    now=now or datetime.now(timezone.utc)
    if not query:return list(rows)
    ranked=sorted(rows,key=lambda row:score_history(query,row['request'],row.get('saved'),relevance,now),reverse=True)
    # Retain the latest two for conversational references; suppress stale,
    # unrelated history from normal prompts, not the journal/semantic shortlist.
    recent={row['request'] for row in rows[:2]}
    return [row for row in ranked if row['request'] in recent or relevance(query,row['request'])>=0.15 or age_days(row.get('saved'),now)<=7]
