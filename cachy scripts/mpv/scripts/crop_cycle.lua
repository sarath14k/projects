-- Cycle through crop ratios (VLC style)
-- Keybinding: 'c' (default)

local crop_ratios = {
    {name = "Disable", vf = ""},
    {name = "16:9", vf = "crop=iw:iw/1.7777"},
    {name = "4:3", vf = "crop=ih*1.3333:ih"},
    {name = "1:1", vf = "crop=ih:ih"},
    {name = "2.35:1", vf = "crop=iw:iw/2.35"}
}

local current_index = 0

local function cycle_crop()
    current_index = current_index + 1
    if current_index > #crop_ratios then
        current_index = 1
    end

    local crop = crop_ratios[current_index]
    mp.commandv("set", "vf", crop.vf)
    mp.osd_message("Crop: " .. (crop.vf == "" and "Disabled" or crop.name))
end

mp.add_key_binding("c", "cycle_crop", cycle_crop)
