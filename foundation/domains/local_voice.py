"""Optional local voice engines. No external API requests."""
import math
import re
from pathlib import Path

def synthesize_voice(text, output, voice_id=None, rate=165):
    import pyttsx3
    if not isinstance(text,str) or not 1 <= len(text.strip()) <= 3000:
        raise ValueError("Narration must contain 1–3000 characters")
    if not 100 <= int(rate) <= 220:
        raise ValueError("Invalid speech rate")
    output = Path(output)
    if output.suffix.lower() != ".wav" or output.exists():
        raise ValueError("Expected new WAV output")
    engine = pyttsx3.init()
    try:
        voices = engine.getProperty("voices")
        if voice_id is not None:
            if voice_id not in {v.id for v in voices}:
                raise ValueError("Voice not installed")
            engine.setProperty("voice",voice_id)
        engine.setProperty("rate",int(rate))
        engine.save_to_file(text.strip(),str(output))
        engine.runAndWait()
        if not output.is_file() or output.stat().st_size <= 44:
            raise RuntimeError("Speech engine produced no audio")
    finally:
        engine.stop()
    return output

def available_voices():
    import pyttsx3
    engine = pyttsx3.init()
    try:
        return [{"id":v.id,"name":v.name} for v in engine.getProperty("voices")]
    finally:
        engine.stop()

def transcribe_local(source, model_directory, language=None):
    """Use a preinstalled faster-whisper model; never download models implicitly."""
    from faster_whisper import WhisperModel
    model_directory = Path(model_directory)
    if not model_directory.is_dir():
        raise RuntimeError("Install a local Whisper model first")
    if language not in (None,"hi","en"):
        raise ValueError("Unsupported language")
    model = WhisperModel(str(model_directory),device="cpu",compute_type="int8",local_files_only=True,cpu_threads=2)
    segments, info = model.transcribe(str(source),language=language,beam_size=1,vad_filter=True)
    result=[]
    for s in segments:
        if len(result)>=2000:
            raise ValueError("Too many subtitle segments")
        if math.isfinite(s.start) and math.isfinite(s.end) and 0<=s.start<s.end:
            result.append({"start":s.start,"end":s.end,"text":s.text.strip()[:500]})
    return {"language":info.language,"segments":result}

def to_srt(segments):
    def stamp(t):
        ms=round(float(t)*1000)
        if ms<0:
            raise ValueError("Negative subtitle time")
        h,ms=divmod(ms,3600000)
        m,ms=divmod(ms,60000)
        s,ms=divmod(ms,1000)
        return f"{h:02}:{m:02}:{s:02},{ms:03}"
    blocks=[]
    for i,seg in enumerate(segments,1):
        if float(seg["end"])<=float(seg["start"]):
            raise ValueError("Invalid subtitle range")
        text=re.sub(r"[\r\n]+"," ",str(seg["text"])).strip()
        blocks.append(f"{i}\n{stamp(seg['start'])} --> {stamp(seg['end'])}\n{text}\n")
    return "\n".join(blocks)


def generate_voice_asset(store, workspace_id, text, voice_id=None, rate=165):
    import uuid, wave, hashlib
    from ..config import project_root
    root=project_root().resolve()
    folder=root/"data"/"m19_output"
    folder.mkdir(parents=True,exist_ok=True)
    target=folder/("voice_"+uuid.uuid4().hex+".wav")
    try:
        synthesize_voice(text,target,voice_id,rate)
        with wave.open(str(target),"rb") as wav:
            duration=wav.getnframes()/wav.getframerate()
        digest=hashlib.sha256(target.read_bytes()).hexdigest()[:16]
        cur=store.conn.execute("INSERT INTO social_media_assets (workspace_id,filename,file_type,content_type,duration_seconds,resolution,frame_rate,has_audio,checksum,status,thumb_url) VALUES (?,?,'audio','audio/wav',?,'','',1,?,'ready','')",(workspace_id,target.relative_to(root).as_posix(),duration,digest))
        store.conn.commit()
        return {"ok":True,"asset_id":cur.lastrowid,"duration_seconds":duration}
    except Exception:
        target.unlink(missing_ok=True)
        raise

def transcribe_asset(store,workspace_id,asset_id,language=None):
    import os
    from ..config import project_root
    root=project_root().resolve()
    row=store.conn.execute("SELECT filename,file_type,duration_seconds FROM social_media_assets WHERE id=? AND workspace_id=?",(int(asset_id),workspace_id)).fetchone()
    if not row or row[1] not in ("audio","video") or not 0<float(row[2] or 0)<=600:
        raise ValueError("Select an audio or video asset up to ten minutes")
    source=(root/row[0]).resolve()
    if not source.is_relative_to(root/"data") or not source.is_file():
        raise ValueError("Asset unavailable")
    model=os.getenv("SHAH_WHISPER_MODEL_DIR")
    if not model:
        raise RuntimeError("Server Whisper model not configured")
    result=transcribe_local(source,model,language)
    return {"ok":True,**result,"srt":to_srt(result["segments"])}


def validate_srt(value, duration):
    """Accept plain timed text only, within the final reel duration."""
    blocks=re.split(r"\n\s*\n",value.replace("\r\n","\n").strip())
    if len(blocks)>300:
        raise ValueError("Too many subtitles")
    segments=[]
    def seconds(stamp):
        h,m,s,ms=map(int,re.split(r"[:,]",stamp))
        if m>=60 or s>=60:
            raise ValueError("Invalid subtitle timestamp")
        return h*3600+m*60+s+ms/1000
    for block in blocks:
        lines=block.splitlines()
        if len(lines)<3 or not lines[0].isdigit():
            raise ValueError("Invalid SRT block")
        match=re.fullmatch(r"(\d{2}:\d{2}:\d{2},\d{3}) --> (\d{2}:\d{2}:\d{2},\d{3})",lines[1])
        if not match:
            raise ValueError("Invalid SRT timing")
        start,end=map(seconds,match.groups())
        caption=" ".join(lines[2:]).strip()
        if not 0<=start<end<=duration+0.001 or not caption or len(caption)>500 or any(c in caption for c in "<>{}\\"):
            raise ValueError("Invalid subtitle text or duration")
        segments.append({"start":start,"end":end,"text":caption})
    return to_srt(segments)
