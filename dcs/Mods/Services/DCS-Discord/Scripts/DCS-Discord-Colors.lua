-- The main color of each set and the text shadow, as the overlay and the Options page know them, and
-- how a pick reaches the bridge. DCS runs the two in separate Lua environments, so each loads its own copy of this and
-- they share a file.

local lfs   = require('lfs')
local U     = require('me_utilities')
local Tools = require('tools')
local JSON  = loadfile("Scripts\\JSON.lua")()

local FILE   = lfs.writedir() .. 'Config/DCSDiscordColors.lua'
local REREAD = 1 -- seconds before what the other side wrote is looked for

local inUse, inUseAt
local data   -- heard: each set's color as the bridge last said; pending: picked, not yet saved by it
local readAt
local sent   -- the picked colors the bridge was last told about

local Colors = {
    PORT = 7788, -- where the bridge sends its status
    CONFIG = lfs.writedir() .. 'Config/DCSDiscordConfig.lua', -- the overlay's own settings
    -- the two color sets until the bridge says otherwise; as in channel_filter.py
    DEFAULTS = {
        primary = {
            current_channel_color   = "ffff80",
            speaker_color           = "ffff00",
            prev_next_channel_color = "bfbf00",
            channel_list_color      = "bfbf00",
        },
        secondary = {
            current_channel_color   = "80e080",
            speaker_color           = "00c000",
            prev_next_channel_color = "009000",
            channel_list_color      = "009000",
        },
    },
}

function Colors.valid(value)
    return type(value) == "string" and value:match("^%x%x%x%x%x%x$") ~= nil
end

local function read()
    local tbl = Tools.safeDoFile(FILE, false)
    data = tbl and type(tbl.colors) == "table" and tbl.colors or {}
    data.heard = type(data.heard) == "table" and data.heard or {}
    data.pending = type(data.pending) == "table" and data.pending or {}
    readAt = os.clock()
end

local function refresh()
    if not data or os.clock() - readAt >= REREAD then
        read()
    end
end

local function save()
    U.saveInFile(data, 'colors', FILE)
end

-- The color of a set: as picked, else as the bridge last said, else the default
function Colors.get(which)
    refresh()
    local color = data.pending[which] or data.heard[which]
    return Colors.valid(color) and color or Colors.DEFAULTS[which].speaker_color
end

-- Whether the text has a shadow: as picked, else as the bridge last said, else it has
function Colors.shadow()
    refresh()
    local on = data.pending.shadow
    if on == nil then
        on = data.heard.shadow
    end
    return on ~= false
end

function Colors.pickShadow(on)
    read()
    data.pending.shadow, sent = on, nil
    save()
end

-- Which set the overlay is showing, as its key last left it
function Colors.inUse()
    if not inUse or os.clock() - inUseAt >= REREAD then
        local tbl = Tools.safeDoFile(Colors.CONFIG, false)
        inUse = tbl and tbl.config and tbl.config.use == "secondary" and "secondary" or "primary"
        inUseAt = os.clock()
    end
    return inUse
end

function Colors.pick(which, color)
    read()
    data.pending[which], sent = color, nil
    save()
end

-- Notes the colors and shadow in a status packet, and forgets a pick once settings.ini has it
function Colors.heard(packet)
    refresh()
    local news = {}
    -- older apps have only one set
    for which, set in pairs({ primary = packet.colors, secondary = packet.secondaryColors }) do
        local color = type(set) == "table" and set.speaker_color
        if Colors.valid(color) and (data.heard[which] ~= color or data.pending[which] == color) then
            news[which] = color
        end
    end
    local shadow = packet.textShadow -- older apps don't send it
    if type(shadow) == "boolean" and (data.heard.shadow ~= shadow or data.pending.shadow == shadow) then
        news.shadow = shadow
    end
    if not next(news) then
        return
    end

    read()
    for which, value in pairs(news) do
        data.heard[which] = value
        if data.pending[which] == value then
            data.pending[which] = nil
        end
    end
    save()
end

-- Tells the bridge what was picked, when that changes or the bridge does, until it has them
function Colors.send(udp, ip, port)
    refresh()
    local primary, secondary = data.pending.primary, data.pending.secondary
    local shadow = data.pending.shadow
    if not (primary or secondary) and shadow == nil then
        sent = nil
        return
    end
    if not udp or not ip then
        return
    end
    local key = table.concat({ tostring(primary), tostring(secondary), tostring(shadow), ip, port }, " ")
    if key ~= sent then
        sent = key
        local message = { command = "colors", primary = primary, secondary = secondary, textShadow = shadow }
        udp:sendto(JSON:encode(message), ip, port)
    end
end

return Colors
