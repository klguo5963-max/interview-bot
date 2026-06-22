import json
from datetime import datetime
from pathlib import Path

def archive_running(session_id):
    data = json.load(open(f'data/running/{session_id}.json'))
    rounds = data.get('rounds', [])
    if not rounds:
        print('No rounds')
        return
    
    now = datetime.now()
    ts = now.strftime("%Y-%m-%d-%H%M")
    short_id = abs(hash(session_id)) % 1000000
    filename = f"{ts}-{short_id:06d}.json"
    
    mode = data.get('mode', 'full') or 'full'
    dir_path = Path(f'data/{mode}')
    dir_path.mkdir(parents=True, exist_ok=True)
    
    record = {
        "id": filename.replace(".json", ""),
        "mode": mode,
        "date": now.strftime("%Y-%m-%d %H:%M"),
        "config": {
            "resume": (data.get('resume') or '')[:100],
            "jd": (data.get('jd') or '')[:100],
            "num_questions": len(rounds),
        },
        "num_questions": len(rounds),
        "rounds": rounds,
        "report": None,
    }
    
    filepath = dir_path / filename
    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(record, f, ensure_ascii=False, indent=2)
    print(f'Saved {len(rounds)} rounds to {filepath}')

archive_running('dbd78f59')
print('Done')
