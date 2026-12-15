"""Link all recognized assets in the user's Colab Models directory, without copying."""
import argparse,json,re
from pathlib import Path
PACKS={'ComfyUI_Wan22_Models','ComfyUI_QwenWan_Models','LTX_Video_2B','MiniMax_piH3_4step'}
CATEGORIES={'diffusion_models','text_encoders','clip_vision','vae','loras','checkpoints','detection'}
EXT={'.safetensors','.pt','.pth','.ckpt','.onnx','.gguf','.pkl','.npz','.npy'}

def plan_for(p):
 pack,*parts=p.parts
 if not parts:return None
 if pack in PACKS and parts[0] in CATEGORIES:return Path(*parts)
 if pack=='DreamShaper8_LCM':return Path('checkpoints',*parts)
 if pack=='Ming_0.2_INT8':
  name=parts[-1]
  category='vae' if '_vae_' in name else ('text_encoders' if '_ling_' in name else 'diffusion_models')
  return Path(category,*parts)
 if pack=='RelayVSR':
  if len(parts)==1:return Path('vae' if '_vae_' in parts[0] else 'diffusion_models',parts[0])
  if parts[0]=='RelayVSR_X4':return Path('relayvsr',*parts)
 return None

def run(src, workspace, apply=False):
 src=src.resolve(strict=True)
 comfy=workspace/'ComfyUI'/'models'
 if not comfy.is_dir():raise ValueError('Existing ComfyUI models directory not found')
 shared=workspace/'shared_models'
 results=[]
 for f in sorted(src.rglob('*')):
  if not f.is_file() or f.suffix.lower() not in EXT:continue
  rel=f.relative_to(src)
  if not f.resolve(strict=True).is_relative_to(src):continue
  route=plan_for(rel)
  item={'file':rel.as_posix(),'bytes':f.stat().st_size,'route':route.as_posix() if route else None}
  if rel.parts[0]=='RGBMoCap':item['route']='shared_models/RGBMoCap/'+Path(*rel.parts[1:]).as_posix()
  if apply and route:
   dest=comfy/route
   dest.parent.mkdir(parents=True,exist_ok=True)
   if not dest.parent.resolve().is_relative_to(comfy.resolve()): raise ValueError('Unexpected model directory link')
   if dest.is_symlink() or dest.exists(): item['status']='preserved_existing'
   else: dest.symlink_to(f); item['status']='linked'
  results.append(item)
 if (src/'RGBMoCap').is_dir() and apply:
  shared.mkdir(exist_ok=True)
  d=shared/'RGBMoCap'
  if not (d.is_symlink() or d.exists()):d.symlink_to(src/'RGBMoCap',target_is_directory=True)
 return {'count':len(results),'total_bytes':sum(x['bytes'] for x in results),'items':results,'copied_bytes':0}
if __name__=='__main__':
 p=argparse.ArgumentParser()
 p.add_argument('--source',type=Path,default=Path('/content/drive/MyDrive/Colab/Models'))
 p.add_argument('--workspace',type=Path,default=Path('/content/colab_studio'))
 p.add_argument('--apply',action='store_true')
 a=p.parse_args()
 if a.apply:
  if str(a.source)!='/content/drive/MyDrive/Colab/Models' or not Path('/content/drive').is_mount():
   raise SystemExit('Google Drive is not mounted at the authorized path')
 print(json.dumps(run(a.source,a.workspace,a.apply),ensure_ascii=True))
