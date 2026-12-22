-- Open the MPV_Share_Audio setup window (Ctrl+Shift+S)
local utils = require 'mp.utils'

local function enable_sharing()
    mp.osd_message("Opening audio setup window...", 3)
    utils.subprocess_detached({
        args = {"kitty", "--title", "MPV Share Audio", "-e", "mpv-share-audio"},
    })
end

mp.add_key_binding("Ctrl+Shift+s", "enable-sharing", enable_sharing)
mp.msg.info("Audio sharing keybind loaded: Ctrl+Shift+S")
