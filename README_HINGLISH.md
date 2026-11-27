# VEXCLIP AI — Android se deploy karne ke liye

## Ye project kya karta hai?
- YouTube URL input (sirf apne/authorized videos ke liye; source fetching platform restrictions par depend karta hai)
- MP4/MOV/WEBM upload fallback
- FFmpeg se 9:16 vertical clips export
- `faster-whisper` available hone par speech transcript ke candidate moments score karta hai
- Whisper available/working na ho to video ke evenly-spaced sample clips banata hai — unhe viral/AI-selected samajhna nahi hai.

## Zaroori limitations
- Ye starter app hai, OpusClip-level face tracking, speaker reframing, animated captions ya guaranteed viral scoring nahi.
- YouTube URL extraction kabhi bhi private, age/region restricted, login-required, ya platform-blocked video par fail ho sakta hai.
- Sirf wahi videos process karein jinhe use/edit karne ka adhikar aapke paas hai. YouTube/third-party platform terms aur copyright follow karein.
- Render free instances sleep/limits kar sakte hain; video processing memory/time limits ki wajah se fail ho sakti hai. Large/long videos ke liye paid compute ya apna server chahiye.
- Free hosting par `work/` temporary storage hai; clips permanently store nahi hote. App mein login, queue, expiry cleanup, storage bucket, rate limits aur abuse protection add karna production se pehle zaroori hai.

## Android se deploy (GitHub + Render)
1. GitHub account banayein aur sign in karein.
2. GitHub par `vexclip-ai` naam ka **new public repository** banayein.
3. Is ZIP ko extract karein. GitHub mobile website par repository kholkar **Add file → Upload files** se extracted project ki saari files/folders upload karein. `static` folder ke andar 3 files bhi upload honi chahiye.
4. Render.com par sign in karke **New + → Blueprint** select karein.
5. GitHub connect karke `vexclip-ai` repository choose karein. Render `render.yaml` padhega; service create/deploy karein.
6. Deploy complete hone par Render ek `https://....onrender.com` URL dega. Use Android Chrome mein open karein.

## Local run (computer)
Python 3.11+ aur FFmpeg install hon:
```bash
pip install -r requirements.txt
uvicorn app:app --reload
```
Browser: http://127.0.0.1:8000

## Health check
`/health` open karne par `{"status":"ok","app":"VEXCLIP AI"}` milna chahiye.
