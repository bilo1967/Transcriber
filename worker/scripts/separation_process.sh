#!/bin/bash
# Dispatcher per modelli di separazione audio.
#
# Contratto col worker:
#   $1 = file audio di input già preparato
#   $2 = directory di lavoro del task
#   $3 = file ZIP finale
#   $4 = opzioni JSON (model, mp3_bitrate, force_mono, ...)
#
# Per aggiungere un motore:
#   1. creare una funzione run_<motore> che copi gli stem in $STEMS_DIR;
#   2. aggiungere il modello al case finale.
# Il confezionamento MP3/ZIP rimane comune.

set -euo pipefail

if [ "$#" -ne 4 ]; then
    echo "Uso: $0 INPUT WORKDIR OUTPUT OPTIONS_JSON" >&2
    exit 2
fi

INPUT="$1"
WORKDIR="$2"
OUTPUT="$3"
OPTIONS_JSON="$4"

# Percorsi MossFormer2. Possono essere sovrascritti mediante variabili d'ambiente.
# MOSSFORMER2_MODEL_DIR deve contenere checkpoints/MossFormer2_SS_16K/.
MOSSFORMER2_SCRIPT="${MOSSFORMER2_SCRIPT:-/opt/whisper-worker/python_scripts/mossformer2/extract_voice.py}"
MOSSFORMER2_MODEL_DIR="${MOSSFORMER2_MODEL_DIR:-/opt/whisper-worker/models/mossformer2}"

# VoxLock
VOXLOCK_SCRIPT="${VOXLOCK_SCRIPT:-/opt/whisper-worker/python_scripts/voxlock/voxlock_cli.py}"

# Percorsi Hush/Weya NC standalone.
HUSH_SCRIPT="${HUSH_SCRIPT:-/opt/whisper-worker/python_scripts/hush/hush_process.py}"
HUSH_LIBRARY="${HUSH_LIBRARY:-/opt/whisper-worker/lib/libweya_nc.so}"
HUSH_MODEL="${HUSH_MODEL:-/opt/whisper-worker/models/hush/advanced_dfnet16k_model_best_onnx.tar.gz}"

CONDA_SH="/opt/miniconda3/etc/profile.d/conda.sh"
COMMON_SH="/opt/whisper-worker/scripts/common.sh"

source "$CONDA_SH"
source "$COMMON_SH"

MODEL=$(jq -r '.model // "htdemucs"' <<<"$OPTIONS_JSON")
OUTPUT_FORMAT=$(jq -r '.output_format // "zip"' <<<"$OPTIONS_JSON")
MP3_BITRATE=$(jq -r '.mp3_bitrate // 256' <<<"$OPTIONS_JSON")
FORCE_MONO=$(jq -r '.force_mono // false' <<<"$OPTIONS_JSON")

if [ "$OUTPUT_FORMAT" != "zip" ]; then
    echo "ERRORE: la separazione richiede output_format=zip" >&2
    exit 1
fi

STEMS_DIR="$WORKDIR/stems"
RESULT_DIR="$WORKDIR/result"
mkdir -p "$STEMS_DIR" "$RESULT_DIR"

# Copia nel contenitore comune tutti i file audio prodotti da un motore.
# I nomi vengono conservati; eventuali duplicati ricevono un suffisso numerico.
collect_audio_files() {
    local source_dir="$1"
    local source_file base stem ext destination suffix
    local -a files=()

    mapfile -d '' files < <(
        find "$source_dir" -type f \
            \( -iname '*.wav' -o -iname '*.mp3' -o -iname '*.m4a' \
               -o -iname '*.flac' -o -iname '*.ogg' -o -iname '*.weba' \) \
            -print0 | sort -z
    )

    if [ "${#files[@]}" -eq 0 ]; then
        echo "ERRORE: il modello non ha prodotto file audio" >&2
        return 1
    fi

    for source_file in "${files[@]}"; do
        base=$(basename "$source_file")
        destination="$STEMS_DIR/$base"

        if [ -e "$destination" ]; then
            stem="${base%.*}"
            ext="${base##*.}"
            suffix=2
            while [ -e "$STEMS_DIR/${stem}_${suffix}.${ext}" ]; do
                suffix=$((suffix + 1))
            done
            destination="$STEMS_DIR/${stem}_${suffix}.${ext}"
        fi

        cp -- "$source_file" "$destination"
    done
}

run_demucs() {
    local model="$1"
    local demucs_input="$WORKDIR/demucs_input.wav"
    local demucs_out="$WORKDIR/demucs_out"
    local model_out

    conda activate whisp-worker

    # Preparazione specifica per Demucs. Il worker può quindi consegnare
    # direttamente il file originale, senza una conversione comune preventiva.
    ffmpeg -nostdin -hide_banner -loglevel error -y \
        -i "$INPUT" \
        -vn \
        -ac 2 \
        -ar 44100 \
        -c:a pcm_s16le \
        "$demucs_input"

    mkdir -p "$demucs_out"

    echo "Esecuzione Demucs: modello $model" >&2
    demucs \
        -n "$model" \
        --two-stems vocals \
        -o "$demucs_out" \
        "$demucs_input"

    model_out="$demucs_out/$model/demucs_input"

    if [ ! -s "$model_out/vocals.wav" ] || \
       [ ! -s "$model_out/no_vocals.wav" ]; then
        echo "ERRORE: Demucs non ha prodotto entrambi gli stem" >&2
        return 1
    fi

    cp -- "$model_out/vocals.wav" "$STEMS_DIR/vocals.wav"
    cp -- "$model_out/no_vocals.wav" "$STEMS_DIR/no_vocals.wav"
}

run_mossformer2() {
    local mossformer_out="$WORKDIR/mossformer2_out"
    local checkpoint="$MOSSFORMER2_MODEL_DIR/checkpoints/MossFormer2_SS_16K/last_best_checkpoint.pt"

    conda activate mossformer2

    if [ ! -f "$MOSSFORMER2_SCRIPT" ]; then
        echo "ERRORE: extract_voice.py non trovato: $MOSSFORMER2_SCRIPT" >&2
        return 1
    fi

    if [ ! -f "$checkpoint" ]; then
        echo "ERRORE: checkpoint MossFormer2 non trovato: $checkpoint" >&2
        return 1
    fi

    mkdir -p "$mossformer_out"

    echo "Esecuzione MossFormer2" >&2
    # ClearVoice risolve la directory checkpoints relativamente alla directory
    # corrente: per questo l'esecuzione avviene da MOSSFORMER2_MODEL_DIR.
    (
        cd "$MOSSFORMER2_MODEL_DIR"
        python "$MOSSFORMER2_SCRIPT" \
            --input-file "$INPUT" \
            --chunk-seconds 0 \
            --output-format wav \
            --device cuda \
            --dest-dir "$mossformer_out"
    )

    collect_audio_files "$mossformer_out"
}

run_hush() {
    local hush_out="$WORKDIR/hush_out"
    local hush_wav="$hush_out/hush.wav"

    conda activate whisp-worker

    if [ ! -f "$HUSH_SCRIPT" ]; then
        echo "ERRORE: hush_process.py non trovato: $HUSH_SCRIPT" >&2
        return 1
    fi
    if [ ! -f "$HUSH_LIBRARY" ]; then
        echo "ERRORE: libreria Hush non trovata: $HUSH_LIBRARY" >&2
        return 1
    fi
    if [ ! -f "$HUSH_MODEL" ]; then
        echo "ERRORE: modello ONNX Hush non trovato: $HUSH_MODEL" >&2
        return 1
    fi

    mkdir -p "$hush_out"

    echo "Esecuzione Hush" >&2
    python "$HUSH_SCRIPT" \
        --input-file "$INPUT" \
        --output-file "$hush_wav" \
        --lib "$HUSH_LIBRARY" \
        --model "$HUSH_MODEL"

    if [ ! -s "$hush_wav" ]; then
        echo "ERRORE: Hush non ha prodotto il file di output" >&2
        return 1
    fi

    cp -- "$hush_wav" "$STEMS_DIR/hush.wav"
}

run_voxlock() {
    local voxlock_dir="$WORKDIR/voxlock_out"
    local voxlock_input="$voxlock_dir/input.wav"
    local voxlock_wav="$voxlock_dir/voxlock.wav"

    if [ ! -x "$VOXLOCK_SCRIPT" ]; then
        echo "ERRORE: launcher VoxLock non trovato o non eseguibile: $VOXLOCK_SCRIPT" >&2
        return 1
    fi

    mkdir -p "$voxlock_dir"

    echo "Preparazione input per VoxLock" >&2

    ffmpeg \
        -nostdin \
        -hide_banner \
        -loglevel error \
        -y \
        -i "$INPUT" \
        -vn \
        -ac 1 \
        -ar 16000 \
        -c:a pcm_f32le \
        "$voxlock_input"

    if [ ! -s "$voxlock_input" ]; then
        echo "ERRORE: conversione dell'input per VoxLock fallita" >&2
        return 1
    fi

    echo "Esecuzione VoxLock (CUDA, FP32)" >&2

    local -a reference_args=()
    local reference
    reference=$(jq -r '.inputs.voice_reference.path // empty' <<<"$OPTIONS_JSON")
    if [ -n "$reference" ]; then
        reference_args=(--sample "$reference")
    fi

    "$VOXLOCK_SCRIPT" \
        --device cuda \
        --precision fp32 \
        "${reference_args[@]}" \
        --out "$voxlock_wav" \
        "$voxlock_input"

    if [ ! -s "$voxlock_wav" ]; then
        echo "ERRORE: VoxLock non ha prodotto il file di output" >&2
        return 1
    fi

    cp -- "$voxlock_wav" "$STEMS_DIR/voxlock.wav"
}



package_stems() {
    local source_file base output_mp3
    local -a stems=()
    local -a mp3_args=(
        -codec:a libmp3lame
        -b:a "${MP3_BITRATE}k"
    )

    if [ "$FORCE_MONO" = "true" ]; then
        mp3_args+=(-ac 1)
    fi

    mapfile -d '' stems < <(find "$STEMS_DIR" -maxdepth 1 -type f -print0 | sort -z)

    if [ "${#stems[@]}" -eq 0 ]; then
        echo "ERRORE: nessuno stem da inserire nello ZIP" >&2
        return 1
    fi

    for source_file in "${stems[@]}"; do
        base=$(basename "$source_file")
        output_mp3="$RESULT_DIR/${base%.*}.mp3"

        ffmpeg -y -i "$source_file" "${mp3_args[@]}" "$output_mp3" 2>/dev/null
    done

    # L'array evita problemi con nomi contenenti spazi e non include directory.
    local -a result_files=()
    mapfile -d '' result_files < <(find "$RESULT_DIR" -maxdepth 1 -type f -name '*.mp3' -print0 | sort -z)
    zip -j "$OUTPUT" "${result_files[@]}" >/dev/null
}

case "$MODEL" in
    htdemucs|htdemucs_ft)
        run_demucs "$MODEL"
        ;;
    mossformer2)
        run_mossformer2
        ;;
    hush)
        run_hush
        ;;
    voxlock)
        run_voxlock
        ;;
    # Estensioni future:
    # sepformer3)
    #     run_sepformer3
    #     ;;
    # tiger)
    #     run_tiger
    #     ;;
    *)
        echo "ERRORE: modello di separazione non supportato: $MODEL" >&2
        exit 1
        ;;
esac

package_stems

if [ ! -s "$OUTPUT" ]; then
    echo "ERRORE: file ZIP non creato o vuoto" >&2
    exit 1
fi

echo "Separazione completata con $MODEL: $OUTPUT" >&2
exit 0

