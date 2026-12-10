// js/ffmpeg-tools.js (basato sul tuo conv.js)
let ffmpeg = null;
let fetchFile = null;
let ffmpegReady = false;
let ffmpegInitPromise = null;

/**
 * Inizializza FFmpeg.wasm (va chiamato una volta all'avvio della pagina).
 * @returns {Promise<void>}
 */
async function initFFmpegTools() {
    if (ffmpegReady) return;
    if (ffmpegInitPromise) return ffmpegInitPromise;
    
    ffmpegInitPromise = (async () => {
        try {
            const FFMPEG = await window.createFFmpegInstance();
            ffmpeg = FFMPEG.ffmpeg;
            fetchFile = FFMPEG.fetchFile;
            // Opzionale: imposta log level
            ffmpeg.setLogLevel('level+info');
            ffmpegReady = true;
            console.log('FFmpeg.wasm ready');
        } catch (err) {
            console.error('FFmpeg init failed:', err);
            throw err;
        }
    })();
    return ffmpegInitPromise;
}

/**
 * Verifica se un file è video (in base all'estensione).
 * @param {File} file 
 * @returns {boolean}
 */
function isVideoFile(file) {
    const videoExts = ['mp4', 'm4v', 'webm', 'mkv', 'avi', 'mov', 'flv', 'wmv', 'mpeg', 'mpg', '3gp'];
    const ext = file.name.split('.').pop().toLowerCase();
    return videoExts.includes(ext);
}

/**
 * Estrae l'audio da un file video (o audio) e restituisce un Blob nel formato richiesto.
 * @param {File} file - File originale (video o audio)
 * @param {string} targetFormat - Formato audio di destinazione ('mp3', 'm4a', 'wav')
 * @param {Function} onProgress - Callback opzionale per aggiornare UI (percentuale 0-1)
 * @returns {Promise<Blob>} - Blob audio nel formato richiesto.
 */
async function extractAudioFromVideo(file, targetFormat = 'mp3', onProgress = null) {
    if (!ffmpegReady) {
        await initFFmpegTools();
    }
    
    const inputFileName = file.name;
    const outputFileName = `output.${targetFormat}`;
    
    // Pulisci filesystem virtuale (come in conv.js removeFiles)
    const files = await ffmpeg.listDir('.');
    for (const entry of files) {
        if (!entry.isDir) {
            await ffmpeg.deleteFile(entry.name);
        }
    }
    
    // Scrive il file originale
    await ffmpeg.writeFile(inputFileName, await fetchFile(file));
    
    // Opzionale: analizza con getMediaInfo (come analyzeFile)
    let fileInfo = {};
    try {
        fileInfo = await ffmpeg.getMediaInfo(inputFileName);
    } catch(e) {
        console.warn("Could not get media info", e);
    }
    if (!fileInfo.streams || !fileInfo.streams.some(s => s.codec_type === 'audio')) {
        throw new Error('Il file selezionato non contiene tracce audio');
    }
    
    // Costruzione comando ffmpeg (simile a convertMediaFile)
    let args = ['-i', inputFileName, '-vn']; // no video
    if (targetFormat === 'mp3') {
        args.push('-acodec', 'libmp3lame', '-ab', '128k');
    } else if (targetFormat === 'm4a') {
        args.push('-acodec', 'aac', '-ab', '128k');
    } else if (targetFormat === 'wav') {
        args.push('-acodec', 'pcm_s16le');
    }
    args.push(outputFileName);
    
    // Gestione progresso (come in conv.js)
    if (onProgress) {
        const progressHandler = ({ progress }) => {
            if (progress && progress >= 0 && progress <= 1) {
                onProgress(progress);
            }
        };
        ffmpeg.on('progress', progressHandler);
        try {
            await ffmpeg.exec(args);
        } finally {
            ffmpeg.off('progress', progressHandler);
        }
    } else {
        await ffmpeg.exec(args);
    }
    
    // Leggi il file risultato
    const data = await ffmpeg.readFile(outputFileName);
    const blob = new Blob([data.buffer], { type: `audio/${targetFormat === 'm4a' ? 'mp4' : targetFormat}` });
    
    // Pulizia (come in conv.js, ma non obbligatoria)
    await ffmpeg.deleteFile(inputFileName);
    await ffmpeg.deleteFile(outputFileName);
    
    if (onProgress) onProgress(1);
    return blob;
}


/**
 * Ripacchetta un file WebM non seekable per renderlo seekable
 * (ottimizza la progress bar).
 * @param {string} fileName - Nome del file WebM da riparare.
 * @returns {Promise<void>}
 */
async function repackWebMFile(fileName) {

   if (fileExtension(fileName) === 'webm') {
       
        console.log('conversione webm');
        
        let fileCopy = fileName + ".webm";
        await ffmpeg.exec([
           '-i', fileName,
           '-hide_banner',
           '-vcodec', 'copy',
           '-acodec', 'copy',
            fileCopy
        ]).then(() => { 
            console.log('Ricodifica di ' + fileName + ' in ' + fileCopy); 
        });

        await ffmpeg.deleteFile(fileName).then(() => { 
            console.log('eliminazione di ' + fileName);
        });
        
        await ffmpeg.rename(fileCopy, fileName).then(() => {
            console.log('Rinomino ' + fileCopy + ' in ' + fileName); 
        });
    }    
}

/**
 * Analizza un file multimediale usando ffprobe (getMediaInfo).
 * @param {File} file - File da analizzare.
 * @returns {Promise<Object>} Restituisce un oggetto con:
 *   - hasAudio: boolean
 *   - hasVideo: boolean
 *   - duration: number (secondi) o null se non disponibile
 *   - isSeekable: boolean
 *   - formatName: string (es. "mp4", "webm")
 *   - streams: array (raw streams da ffprobe)
 * @throws {Error} Se il file non è un media valido o non contiene audio/video.
 */
async function analyzeMediaFile(file) {
    if (!ffmpegReady) {
        await initFFmpegTools();
    }
    
    // Pulisci il filesystem virtuale per evitare conflitti
    const files = await ffmpeg.listDir('.');
    for (const entry of files) {
        if (!entry.isDir) {
            await ffmpeg.deleteFile(entry.name);
        }
    }
    
    const inputFileName = file.name;
    await ffmpeg.writeFile(inputFileName, await fetchFile(file));
    
    let info;
    try {
        info = await ffmpeg.getMediaInfo(inputFileName);
    } catch (err) {
        throw new Error(`Impossibile analizzare il file: ${err.message}`);
    } finally {
        await ffmpeg.deleteFile(inputFileName);
    }
    
    // Validazione base (come in conv.js)
    if (!info.streams || !info.format || !info.streams.length) {
        throw new Error('Formato sconosciuto o file non supportato');
    }
    
    const hasAudio = info.streams.some(s => s.codec_type === 'audio');
    const hasVideo = info.streams.some(s => s.codec_type === 'video');
    const isSeekable = info.format && ('duration' in info.format);
    let duration = isSeekable ? parseFloat(info.format.duration) : null;
    
    // Gestione WebM non seekable: se duration è null ma il file è WebM, possiamo tentare un fallback? 
    // Per ora restituiamo null e sarà gestito a livello superiore.
    
    return {
        hasAudio,
        hasVideo,
        duration,
        isSeekable,
        formatName: info.format.format_name,
        streams: info.streams,
        format: info.format
    };
}

/**
 * Applica filtri audio a un Blob esistente (es. loudnorm, mono)
 * mantenendo un bitrate controllato.
 * @param {Blob} inputBlob - Audio da elaborare
 * @param {string} outputFormat - Estensione output ('mp3', 'm4a', 'wav')
 * @param {string} filterString - Stringa filtri ffmpeg
 * @param {number} [bitrate=128] - Bitrate in kbps per mp3/m4a
 * @param {Function} onProgress - Callback (0-1)
 * @returns {Promise<Blob>}
 */
async function processAudioBlob(inputBlob, outputFormat, filterString, bitrate = 128, onProgress = null) {
    if (!ffmpegReady) await initFFmpegTools();

    // Pulisci fs virtuale
    const files = await ffmpeg.listDir('.');
    for (const entry of files) {
        if (!entry.isDir) await ffmpeg.deleteFile(entry.name);
    }

    const inputFileName = 'input_' + Date.now() + '.tmp';
    const outputFileName = 'output.' + outputFormat;

    await ffmpeg.writeFile(inputFileName, await fetchFile(inputBlob));

    // Costruzione argomenti con codec e bitrate come in extractAudioFromVideo
    let args = ['-i', inputFileName, '-af', filterString];

    if (outputFormat === 'mp3') {
        args.push('-acodec', 'libmp3lame', '-ab', bitrate + 'k');
    } else if (outputFormat === 'm4a') {
        args.push('-acodec', 'aac', '-ab', bitrate + 'k');
    } // wav non ha bisogno di codec aggiuntivi

    args.push(outputFileName);

    if (onProgress) {
        const handler = ({ progress }) => {
            if (progress && progress >= 0 && progress <= 1) onProgress(progress);
        };
        ffmpeg.on('progress', handler);
        try {
            await ffmpeg.exec(args);
        } finally {
            ffmpeg.off('progress', handler);
        }
    } else {
        await ffmpeg.exec(args);
    }

    const data = await ffmpeg.readFile(outputFileName);
    const mime = 'audio/' + (outputFormat === 'm4a' ? 'mp4' : outputFormat);
    const outBlob = new Blob([data.buffer], { type: mime });

    console.log(`Processed audio size: ${(outBlob.size / 1024 / 1024).toFixed(2)} MB`);

    // Pulizia
    await ffmpeg.deleteFile(inputFileName);
    await ffmpeg.deleteFile(outputFileName);

    if (onProgress) onProgress(1);
    return outBlob;
}



// Esposizione globale (per essere usata in app.js)
window.ffmpegTools = {
    init: initFFmpegTools,
    isVideoFile,           // contenuto anche in analyzeMediaFile
    extractAudioFromVideo,
    analyzeMediaFile,
    processAudioBlob
};