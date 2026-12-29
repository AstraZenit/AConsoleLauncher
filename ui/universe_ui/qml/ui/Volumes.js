.pragma library

// The Settings › Sound volume rows, shared by every look.
function value(sound, key) {
    return key === "music_volume" ? sound.musicVolume : key === "effects_volume" ? sound.effectsVolume : 0;
}

function rows(sound) {
    return [
        {
            section: "Sound",
            key: "music_volume",
            label: "Music volume",
            type: "slider",
            value: sound.musicVolume,
            display: sound.musicVolume + "%",
            step: 5,
            detail: "Volume of the HOME screen music."
        },
        {
            section: "Sound",
            key: "effects_volume",
            label: "Sound effects volume",
            type: "slider",
            value: sound.effectsVolume,
            display: sound.effectsVolume + "%",
            step: 5,
            detail: "Volume of the launcher's sound effects."
        }
    ];
}

function adjust(sound, key, delta, step) {
    var amount = step || 5;
    var next = Math.max(0, Math.min(100, Math.round((value(sound, key) + delta) / amount) * amount));
    sound.setVolume(key, next);
    return next;
}
