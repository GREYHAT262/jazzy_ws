import whisper
import subprocess
import numpy as np

class AudioTranscriber:
    """Handles low-level hardware mic interactions and transcription."""
    def __init__(self, device="hw:1,6"):
        self.device = device
        self._model = None

    def load_model(self):
        if not self._model:
            print("Loading Whisper")
            self._model = whisper.load_model("tiny")

    def record_and_transcribe(self) -> str:
        self.load_model()
        try:
            proc = subprocess.Popen([
                "ffmpeg", "-y", "-f", "alsa", "-i", self.device, 
                "-ar", "16000", "-ac", "1", "-f", "s16le", "-loglevel", "error", "pipe:1"
            ], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)

            input("Press ENTER to stop recording...")
            proc.terminate()
            out, _ = proc.communicate()
            
            print(f"--- Processing & Transcribing ---")
            
            audio_np = np.frombuffer(out, np.int16).flatten().astype(np.float32) / 32768.0
            result = self._model.transcribe(audio_np, language="en", fp16=False)
            target = result['text'].strip()
            
            print("-" * 30)
            print(f"TRANSCRIPTION: {target}")
            print("-" * 30)
            
            return target
        
        except Exception as e:
            print(f"Audio capture failed: {e}")
            return ""