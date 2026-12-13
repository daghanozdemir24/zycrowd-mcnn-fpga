#!/usr/bin/env bash
# =============================================================================
# scripts/zc_experiments.sh -- ZyCrowd dogruluk deneyleri (bitstream/C kodu DEGISMEZ; yalniz model.bin)
#
#   bash scripts/zc_experiments.sh run [deney ...]   # varsayilan: baseline v2b v2b_cnt v2ab
#   bash scripts/zc_experiments.sh summary           # karsilastirma tablosu
#   bash scripts/zc_experiments.sh promote <deney>   # secilen modeli artifacts/model ve ckpt'ye kopyalar
#
# Her deney (configs/mcnn_gray_160x120_<deney>.yaml) icin, artifacts/exp/<ad>/ altinda:
#   1) egitim (ckpt varsa atlanir; FORCE=1 ile yeniden)   -> ckpt/mcnn_float.pt
#   2) float degerlendirme, Part B test                   -> reports/float_B.csv
#   3) PTQ kalibrasyon + export + model.bin dogrulama     -> model/{qparams.npz, model.bin, model_params.h}
#   4) INT8 altin model (= kart) degerlendirme, Part B    -> reports/int8_B.csv
#   5) Part A test varsa ayni iki degerlendirme           -> reports/{float_A,int8_A}.csv
# "baseline" deneyi egitim yapmaz: mevcut artifacts/ckpt/mcnn_float.pt ve artifacts/model/model.bin'i olcer.
# =============================================================================
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"   # Gorevi: repo koku
cd "$ROOT"
PY="${PY:-$( [[ -x .venv/bin/python ]] && echo .venv/bin/python || echo python3 )}"  # Gorevi: Python yorumlayicisi
EXP_ROOT="artifacts/exp"                                   # Gorevi: deney ciktilari | Bagimlilik: zc_verify/exp_summary.py
CFG_B_BASE="configs/mcnn_gray_160x120.yaml"                # Gorevi: baseline egitim konfigurasyonu
CFG_A="configs/mcnn_gray_160x120_partA.yaml"               # Gorevi: Part A test degerlendirmesi
PART_A_TEST="data/shanghaitech/part_A/test_data/images"    # Gorevi: Part A varlik kontrolu
DEFAULT_EXPS=(baseline v2b v2b_cnt v2ab)                   # Gorevi: varsayilan deney listesi

have_part_a() { compgen -G "$PART_A_TEST/*.jpg" > /dev/null; }

evaluate_all() {  # $1=deney klasoru $2=egitim config $3=ckpt $4=model.bin
  local d="$1" cfg="$2" ckpt="$3" model="$4"
  mkdir -p "$d/reports"
  echo "[zc_exp] $d: float Part B"
  "$PY" -m zc_ml.evaluate --config "$cfg" --ckpt "$ckpt" --out "$d/reports/float_B.csv"
  echo "[zc_exp] $d: INT8 (kart) Part B"
  "$PY" -m zc_quant.evaluate_int8 --config "$cfg" --model "$model" --out "$d/reports/int8_B.csv"
  if have_part_a; then
    echo "[zc_exp] $d: Part A (float + INT8)"
    "$PY" -m zc_ml.evaluate --config "$CFG_A" --ckpt "$ckpt" --out "$d/reports/float_A.csv"
    "$PY" -m zc_quant.evaluate_int8 --config "$CFG_A" --model "$model" --out "$d/reports/int8_A.csv"
  else
    echo "[zc_exp] Part A test seti yok ($PART_A_TEST); Part A degerlendirmesi atlandi."
  fi
}

run_one() {
  local name="$1"
  if [[ "$name" == "baseline" ]]; then
    local d="$EXP_ROOT/baseline"
    for f in artifacts/ckpt/mcnn_float.pt artifacts/model/model.bin; do
      [[ -f "$f" ]] || { echo "[zc_exp] baseline atlandi: $f yok"; return 0; }
    done
    evaluate_all "$d" "$CFG_B_BASE" artifacts/ckpt/mcnn_float.pt artifacts/model/model.bin
    return 0
  fi
  local cfg="configs/mcnn_gray_160x120_${name}.yaml" d="$EXP_ROOT/mcnn_gray_160x120_${name}"
  [[ -f "$cfg" ]] || { echo "[zc_exp] HATA: $cfg yok"; exit 1; }
  if [[ "$name" == *ab* ]] && ! have_part_a; then
    echo "[zc_exp] $name atlandi: Part A yok (data/shanghaitech/part_A)"; return 0
  fi
  mkdir -p "$d/reports" "$d/model"
  local ckpt="$d/ckpt/mcnn_float.pt" done="$d/ckpt/.done"   # .done: egitim SONUNA kadar bitti isareti
  if [[ -f "$done" && "${FORCE:-0}" != "1" ]]; then
    echo "[zc_exp] $name: egitim daha once tamamlanmis, atlandi (yeniden icin FORCE=1)"
  else
    [[ -f "$ckpt" ]] && echo "[zc_exp] $name: yarim kalmis egitim bulundu, bastan baslatiliyor"
    rm -f "$done"
    echo "[zc_exp] $name: egitim basliyor ($cfg)"
    "$PY" -m zc_ml.train --config "$cfg" 2>&1 | tee "$d/reports/train_stdout.log"
    touch "$done"
  fi
  # kalibrasyon konfigurasyonu: quant_int8.yaml'in kopyasi, yollar bu deneye yonlendirilir
  "$PY" - "$cfg" "$ckpt" "$d/model/qparams.npz" "$d/quant.yaml" <<'EOF'
import sys, yaml
q = yaml.safe_load(open("configs/quant_int8.yaml", encoding="utf-8"))
q["train_config"], q["float_ckpt"], q["qparams_out"] = sys.argv[1], sys.argv[2], sys.argv[3]
q.setdefault("export", {})["out_dir"] = sys.argv[3].rsplit("/", 1)[0]
yaml.safe_dump(q, open(sys.argv[4], "w", encoding="utf-8"), sort_keys=False, allow_unicode=True)
EOF
  echo "[zc_exp] $name: kalibrasyon + export"
  "$PY" -m zc_quant.calibrate --config "$d/quant.yaml"
  "$PY" -m zc_quant.export --qparams "$d/model/qparams.npz" --out "$d/model"
  "$PY" -m zc_verify.check_model "$d/model/model.bin"
  evaluate_all "$d" "$cfg" "$ckpt" "$d/model/model.bin"
}

promote() {
  local name="$1" d
  [[ "$name" == "baseline" ]] && { echo "baseline zaten etkin model"; exit 0; }
  d="$EXP_ROOT/mcnn_gray_160x120_${name}"
  for f in "$d/ckpt/mcnn_float.pt" "$d/model/model.bin" "$d/model/model_params.h" "$d/model/qparams.npz"; do
    [[ -f "$f" ]] || { echo "[zc_exp] HATA: $f yok (once: run $name)"; exit 1; }
  done
  local bk="$EXP_ROOT/_yedek_$(date +%Y%m%d_%H%M%S)"
  mkdir -p "$bk"
  cp -a artifacts/model "$bk/model" 2>/dev/null || true
  cp -a artifacts/ckpt "$bk/ckpt" 2>/dev/null || true
  echo "[zc_exp] eski model/ckpt yedeklendi -> $bk"
  mkdir -p artifacts/model artifacts/ckpt
  cp "$d/ckpt/mcnn_float.pt" artifacts/ckpt/mcnn_float.pt
  cp "$d/model/model.bin" "$d/model/model_params.h" "$d/model/qparams.npz" artifacts/model/
  echo "[zc_exp] $name etkin model yapildi. Karta goturmek icin:"
  echo "         make vectors IMAGES=\"data/shanghaitech/part_B/test_data/images/*.jpg\" N_SYN=0 && make sync"
}

cmd="${1:-run}"; shift || true
case "$cmd" in
  run)     exps=("$@"); [[ ${#exps[@]} -gt 0 ]] || exps=("${DEFAULT_EXPS[@]}")
           for e in "${exps[@]}"; do run_one "$e"; done
           "$PY" -m zc_verify.exp_summary --root "$EXP_ROOT" ;;
  summary) "$PY" -m zc_verify.exp_summary --root "$EXP_ROOT" ;;
  promote) [[ $# -eq 1 ]] || { echo "kullanim: $0 promote <deney>"; exit 1; }; promote "$1" ;;
  *)       echo "kullanim: $0 {run [deney ...] | summary | promote <deney>}"; exit 1 ;;
esac
