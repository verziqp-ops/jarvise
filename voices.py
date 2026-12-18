"""Optional local voice conversion. Run through Jarvis after installing Chatterbox."""
import os,sys
from pathlib import Path
base=Path(__file__).resolve().parent/'VoiceLab'
for key in ['HF_HOME','TORCH_HOME','XDG_CACHE_HOME','MPLCONFIGDIR','NUMBA_CACHE_DIR','TEMP','TMP']:
    folder=base/key
    folder.mkdir(parents=True, exist_ok=True)
    os.environ[key]=str(folder)
import torch, soundfile as sf
from chatterbox.vc import ChatterboxVC
model=ChatterboxVC.from_pretrained('cuda' if torch.cuda.is_available() else 'cpu')
if len(sys.argv)==4:
    with torch.inference_mode():
        audio=model.generate(audio=sys.argv[1],target_voice_path=sys.argv[2])
    sf.write(sys.argv[3], audio.detach().cpu().squeeze().numpy(), model.sr)
