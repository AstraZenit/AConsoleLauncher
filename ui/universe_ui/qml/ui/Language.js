.pragma library

// The Settings › Language rows, shared by every look. The row's raw choices stay their native labels, so picking one
// works in any language; the Settings row draws them through the translation layer.
function rows(language) {
    return [
        {
            section: "Language",
            key: "language",
            label: "Language",
            type: "enum",
            value: language.label,
            display: language.label,
            choices: language.labels,
            detail: "The language of the interface."
        }
    ];
}

// Applies the label picked: a raw label ("English", "Español (Latinoamérica)"), its translation, or a code.
function choose(language, key, label) {
    if (key !== "language")
        return;
    var at = language.labels.indexOf(label);
    if (at < 0)
        at = language.codes.indexOf(label);
    for (var i = 0; at < 0 && i < language.labels.length; i++) {
        if (language.tr(language.labels[i], 0) === label)
            at = i;
    }
    if (at >= 0)
        language.setCode(language.codes[at]);
}

function name(language) {
    return language.label;
}
