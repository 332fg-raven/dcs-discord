-- Installing writes version.lua from the VERSION file in the root of the repository.
-- io is not available here, so it is Lua that sets dcs_discord_version.
dofile(current_mod_path .. '/version.lua')

declare_plugin("DCS-Discord", {
    installed = true,
    dirName = current_mod_path,
    developerName = _("DCS-Discord"),
    displayName = _("DCS Discord Overlay"),
    version = dcs_discord_version,
    state = "installed",
    info = _("Shows who is speaking in your Discord voice channel.\n\nRun the DCS-Discord bridge alongside DCS.\n\nLWin + Esc (change it under Options > Controls) switches between the windowed mode, where the overlay can be dragged, and the transparent mode."),
    Skins = {
        { name = "DCS-Discord", dir = "Theme" },
    },
    -- The page under Options > Special
    Options = {
        { name = "DCS-Discord", nameId = "DCS-Discord", dir = "Options", allow_in_simulation = true },
    },
    -- The page under Options > Controls
    InputProfiles = {
        ["DCS-Discord"] = current_mod_path .. '/Input/',
    },
})

plugin_done()
