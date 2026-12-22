local engine = os.getenv("HOME") .. "/projects/pikaHyprland/sub_list.py"
local busy = false

local function download_subs()
    local path = mp.get_property("path")
    if not path or path:match("^%a[%w+.-]*://") then
        return
    end
    if busy then
        mp.osd_message("Subtitle search already running", 2)
        return
    end

    busy = true
    mp.osd_message("Searching subtitles...", 2)
    mp.command_native_async({
        name = "subprocess",
        args = {"python3", engine, path},
        capture_stdout = true,
        capture_stderr = true,
    }, function(success, result, error)
        busy = false
        if not success or not result then
            mp.msg.error("Failed to start subtitle downloader: " .. (error or "unknown error"))
            mp.osd_message("Failed to start subtitle downloader", 3)
            return
        end
        if result.exit_code ~= 0 then
            mp.msg.error("Subtitle downloader exited with code " .. tostring(result.exit_code))
            return
        end
        if not result.stdout then
            return
        end

        for line in result.stdout:gmatch("[^\r\n]+") do
            local sub_path = line:match("^SAVED_SUBFILE:(.+)$")
            if sub_path then
                mp.msg.info("Loading downloaded subtitle: " .. sub_path)
                mp.commandv("sub-add", sub_path, "select")
                mp.set_property("sub-visibility", "yes")
                mp.osd_message("Subtitles loaded: " .. sub_path:match("[^/]+$"), 3)
                return
            end
        end
    end)
end

mp.add_key_binding("S", "download", download_subs)
