local DbOption = require("Options.DbOption")

-- The colour rows are not DCS options: they show and change settings.ini. DCS calls the two functions
-- at the end of the table when the page is opened and left.
local options
local function page(name, container)
    local log = require("log")
    local ok, err = pcall(function()
        options = options or dofile(require("lfs").writedir()
            .. [[Mods\Services\DCS-Discord\Scripts\DCS-Discord-Options.lua]])
        options[name](container)
    end)
    if not ok then
        log.write("DCS-Discord", log.ERROR, tostring(err))
    end
end

return {
    enabled  = DbOption.new():setValue(true):checkbox(),
    showSelf = DbOption.new():setValue(true):checkbox(),
    showJoinLeave = DbOption.new():setValue(true):checkbox(),
    showChannel = DbOption.new():setValue(true):checkbox(),
    autoStart = DbOption.new():setValue(true):checkbox(),
    callbackOnShowDialog = function(container)
        page("show", container)
    end,
    callbackOnClose = function()
        page("close")
    end,
}
