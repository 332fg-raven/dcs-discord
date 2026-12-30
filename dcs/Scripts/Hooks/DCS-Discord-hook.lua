-- Loads the DCS-Discord overlay into DCS's GUI environment.
local ok, err = pcall(function()
    local lfs = require('lfs')
    dofile(lfs.writedir() .. [[Mods\Services\DCS-Discord\Scripts\DCS-Discord-GameGUI.lua]])
end)

if not ok then
    log.write('DCS-Discord', log.ERROR, tostring(err))
end
