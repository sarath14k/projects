-- mpv-share launcher for the currently playing file
local utils = require 'mp.utils'

local function toggle_share()
    local path = mp.get_property("path")
    if not path or path:match("^%a[%w+.-]*://") then
        mp.osd_message("MPV Share: no local file is playing", 3)
        return
    end

    local home = os.getenv("HOME")
    if not home then
        mp.osd_message("MPV Share: HOME is not set", 3)
        return
    end

    local script = home .. "/projects/cachy scripts/scripts/mpv-share"
    utils.subprocess_detached({args = {script, path}})
    mp.osd_message("MPV Share: launching shared player", 2)
end

mp.add_key_binding("Ctrl+s", "toggle-mpv-share", toggle_share)
mp.add_command("toggle-mpv-share", toggle_share)
mp.msg.info("MPV Share launcher loaded (Ctrl+S)")
