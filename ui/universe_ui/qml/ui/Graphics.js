.pragma library

// The Graphics section's rows, shared by every look's Settings page.
function rows(display) {
    return [
        {
            section: "Graphics",
            key: "window_mode",
            label: "Window mode",
            type: "enum",
            value: display.modeLabel,
            display: display.modeLabel,
            choices: display.modeLabels,
            detail: "Windowed, exclusive or borderless fullscreen."
        },
        {
            section: "Graphics",
            key: "resolution",
            label: "Resolution",
            type: "enum",
            value: display.resolutionLabel,
            display: display.resolutionLabel,
            choices: display.resolutionLabels,
            detail: "Window size in Windowed mode."
        }
    ];
}

// Applies the label picked for `key`: a mode id for Window mode, a WxH value for Resolution.
function choose(display, key, label) {
    if (key === "window_mode") {
        var at = display.modeLabels.indexOf(label);
        if (at >= 0)
            display.mode = display.modeIds[at];
        return;
    }
    var index = display.resolutionLabels.indexOf(label);
    if (index >= 0)
        display.resolution = display.resolutions[index];
}
