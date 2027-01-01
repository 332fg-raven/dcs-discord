-- The main colour of each set, as the overlay and the Options page know it, and how a pick reaches
-- the bridge. DCS runs the two in separate Lua environments, so each loads its own copy of this and
-- they share a file.

local lfs   = require('lfs')
local U     = require('me_utilities')
local Tools = require('tools')
local JSON  = loadfile("Scripts\\JSON.lua")()

local FILE   = lfs.writedir() .. 'Config/DCSDiscordColors.lua'
local REREAD = 1 -- seconds before what the other side wrote is looked for

local inUse, inUseAt
local data   -- heard: each set's colour as the bridge last said; pending: picked, not yet saved by it
local readAt
local sent   -- the picked colours the bridge was last told about

local Colors = {
    PORT = 7788, -- where the bridge sends its status
    CONFIG = lfs.writedir() .. 'Config/DCSDiscordConfig.lua', -- the overlay's own settings
    -- the two colour sets until the bridge says otherwise; as in channel_filter.py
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

-- The colour of a set: as picked, else as the bridge last said, else the default
function Colors.get(which)
    refresh()
    local color = data.pending[which] or data.heard[which]
    return Colors.valid(color) and color or Colors.DEFAULTS[which].speaker_color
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

-- Notes the colours in a status packet, and forgets a picked one once settings.ini has it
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
    if not next(news) then
        return
    end

    read()
    for which, color in pairs(news) do
        data.heard[which] = color
        if data.pending[which] == color then
            data.pending[which] = nil
        end
    end
    save()
end

-- Tells the bridge the picked colours, when they change or the bridge does, until it has them
function Colors.send(udp, ip, port)
    refresh()
    local primary, secondary = data.pending.primary, data.pending.secondary
    if not (primary or secondary) then
        sent = nil
        return
    end
    if not udp or not ip then
        return
    end
    local key = table.concat({ tostring(primary), tostring(secondary), ip, port }, " ")
    if key ~= sent then
        sent = key
        udp:sendto(JSON:encode({ command = "colors", primary = primary, secondary = secondary }), ip, port)
    end
end

return Colors
