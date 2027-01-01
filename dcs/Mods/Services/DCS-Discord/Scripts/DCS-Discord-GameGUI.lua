-- DCS-Discord overlay: shows the names sent by the bridge over UDP, and sends it channel commands.
-- Modelled on the overlay in DCS-SimpleRadio Standalone by Ciribob (GPL-3.0).

package.path  = package.path .. ";.\\LuaSocket\\?.lua;.\\Scripts\\?.lua;.\\Scripts\\UI\\?.lua;"
package.cpath = package.cpath .. ";.\\LuaSocket\\?.dll;"

local lfs          = require('lfs')
local log          = require('log')
local socket       = require('socket')
local DCS          = require('DCS')
local Skin         = require('Skin')
local DialogLoader = require('DialogLoader')
local Static       = require('Static')
local Gui          = require('dxgui')
local U            = require('me_utilities')
local Tools        = require('tools')
local JSON         = loadfile("Scripts\\JSON.lua")()

local MOD_FOLDER = lfs.writedir() .. [[Mods\Services\DCS-Discord\]]
local CONFIG     = lfs.writedir() .. 'Config/DCSDiscordConfig.lua' -- remembers the position
local PORT       = 7788
local X, Y       = 20, 200 -- starting position of the overlay
local HEADER     = 20      -- height of the title bar in windowed mode
local WIDTH      = 420 -- wide enough for two channel names on one line
local ROW_HEIGHT = 20
local MAX_ROWS   = 10 -- speakers
local MAX_NOTICES = 5
local MAX_LIST_ROWS = 15 -- of the channel list
local HOLD       = 0.5 -- seconds a name stays after speech stops, to stop flicker
local TIMEOUT    = 3   -- seconds without a packet before all names are dropped
local CHANGED    = 3   -- seconds the channel name shows after a change, if it is otherwise off
local LAUNCH_AFTER = 8 -- seconds of silence before the app is started; it sends at least every 5
local APP_PATH   = MOD_FOLDER .. 'app_path.lua' -- written by the installer

local window, box, udp
local clearSkin, windowedSkin
local config             -- { x, y }: top left corner of the names
local windowed = false   -- true while the overlay has a title bar and can be dragged
local nameSkin, noticeSkin, channelSkin, neighbourSkin, listSkin
local colorsApplied      -- the colours from settings.ini now in use
local rows = {}
local speaking = {}  -- names of others in the last packet
local myName         -- your name, while you are speaking
local lastSpoke = {} -- name -> time last heard
local notices = {}   -- "name joined" / "name left" lines in the last packet
local channel        -- "name (members)" of your voice channel, if you are in one
local channelName    -- without the count, to notice a change of channel
local changedAt      -- when that last happened
local neighbours     -- "< previous | next >", shown for a while after a change
local list           -- { rows, selected, current } while the channel list is shown
local bridgeIp, bridgePort -- where packets come from, and so where commands go
local lastSelf       -- your name, remembered so it can be hidden after you stop
local lastReceived = 0
local lastPaint
local lastTitle
local failed = false
local heard = false      -- true once the bridge has sent anything
local launches = 0       -- attempts to start the app, at most two per DCS session
local launchAt           -- when to make the next one

-- A checkbox on the Options page; on unless the player has unticked it
local function option(name)
    local ok, value = pcall(function()
        local data = _G.OptionsData or require('Options.Data')
        return data.getPlugin("DCS-Discord", name)
    end)
    return not ok or value ~= false
end

local function onMoved()
    if not windowed then
        return
    end

    local screenW, screenH = Gui.GetWindowSize()
    local x, y = window:getPosition()
    local insideX = math.max(math.min(x, screenW - WIDTH), 0)
    local insideY = math.max(math.min(y, screenH - HEADER - ROW_HEIGHT), 0)
    if insideX ~= x or insideY ~= y then
        window:setPosition(insideX, insideY)
    end

    if config.x ~= insideX or config.y ~= insideY + HEADER then
        config.x, config.y = insideX, insideY + HEADER
        U.saveInFile(config, 'config', CONFIG)
    end
end

local function setWindowed(value)
    windowed = false -- so that moving the window here isn't saved as a drag
    window:setSkin(value and Skin.windowSkinChatWrite() or Skin.windowSkinChatMin())
    window:setHasCursor(value)
    -- the title bar goes above the names, so that they stay where they are
    window:setPosition(config.x, math.max(config.y - (value and HEADER or 0), 0))
    box:setSkin(value and windowedSkin or clearSkin)
    windowed = value
    lastPaint = nil -- redraw
end

local function createWindow()
    local tbl = Tools.safeDoFile(CONFIG, false)
    config = tbl and tbl.config or { x = X, y = Y }

    window = DialogLoader.spawnDialogFromFile(MOD_FOLDER .. [[UI\DCS-Discord-Overlay.dlg]])
    box = window.Box

    nameSkin = window.nameTemplate:getSkin()
    noticeSkin = window.noticeTemplate:getSkin()
    channelSkin = window.channelTemplate:getSkin()
    neighbourSkin = window.neighbourTemplate:getSkin()
    listSkin = window.listTemplate:getSkin()
    for i = 1, 2 + MAX_LIST_ROWS + MAX_ROWS + MAX_NOTICES do
        rows[i] = Static.new()
        box:insertWidget(rows[i])
    end

    clearSkin = box:getSkin()
    windowedSkin = window.windowedPanel:getSkin()
    setWindowed(false)
    window:addPositionCallback(onMoved)
    window:setSize(0, 0)
    window:setVisible(true) -- DCS destroys hidden windows, so "hidden" is done by sizing to zero

    udp = socket.udp()
    local ok, err = udp:setsockname("127.0.0.1", PORT)
    if not ok then
        log.write('DCS-Discord', log.ERROR, "Can't listen on UDP port " .. PORT .. ": " .. tostring(err))
    end
    udp:settimeout(0)
end

-- A copy of a label skin in another colour; the template's own colour if that isn't possible
local function tinted(template, color)
    local skin = template:getSkin()
    if type(color) == "string" and color:match("^%x%x%x%x%x%x$") then
        pcall(function()
            skin.skinData.states.released[1].text.color = "0x" .. color .. "ff"
        end)
    end
    return skin
end

local function applyColors(colors)
    local key = tostring(colors.current_channel_color) .. tostring(colors.speaker_color)
        .. tostring(colors.prev_next_channel_color) .. tostring(colors.channel_list_color)
    if key == colorsApplied then
        return
    end
    colorsApplied = key

    channelSkin = tinted(window.channelTemplate, colors.current_channel_color)
    nameSkin = tinted(window.nameTemplate, colors.speaker_color)
    neighbourSkin = tinted(window.neighbourTemplate, colors.prev_next_channel_color)
    listSkin = tinted(window.listTemplate, colors.channel_list_color)
    lastPaint = nil -- redraw
end

local function receive()
    local now = os.clock()
    -- drain the queue so that short bursts of speech aren't missed
    for _ = 1, 50 do
        local data, ip, port = udp:receivefrom()
        if not data then
            break
        end

        local ok, packet = pcall(function() return JSON:decode(data) end)
        if ok and type(packet) == "table" and type(packet.speaking) == "table" then
            heard = true
            bridgeIp, bridgePort = ip, port
            if type(packet.colors) == "table" then
                applyColors(packet.colors)
            end
            speaking = packet.speaking
            if type(packet.channel) == "string" and packet.channel ~= channelName then
                changedAt = now
            end
            channelName = type(packet.channel) == "string" and packet.channel or nil
            notices = type(packet.notices) == "table" and packet.notices or {}
            neighbours = type(packet.prev) == "string" and type(packet.next) == "string"
                and "< " .. packet.prev .. "  |  " .. packet.next .. " >" or nil
            channel = type(packet.channel) == "string"
                and packet.channel .. " (" .. tostring(packet.members) .. ")" or nil
            list = type(packet.list) == "table" and type(packet.list.rows) == "table" and packet.list or nil
            myName = type(packet.self) == "string" and packet.self or nil
            lastReceived = now
            for _, name in ipairs(speaking) do
                lastSpoke[name] = now
            end
            if myName then
                lastSelf, lastSpoke[myName] = myName, now
            end
        end
    end

    if now - lastReceived > TIMEOUT then
        speaking, myName, notices, channel, neighbours, list = {}, nil, {}, nil, nil, nil
    end
    for _, name in ipairs(speaking) do
        lastSpoke[name] = now
    end
    if myName then
        lastSpoke[myName] = now
    end
end

local function paint()
    local names, joinLeave = {}, {}
    if option("enabled") then
        local showSelf = option("showSelf")
        local now = os.clock()
        for name, time in pairs(lastSpoke) do
            if now - time > HOLD then
                lastSpoke[name] = nil
            elseif #names < MAX_ROWS and (showSelf or name ~= lastSelf) then
                table.insert(names, name)
            end
        end
        table.sort(names)
        if option("showJoinLeave") then
            for i = 1, math.min(#notices, MAX_NOTICES) do
                joinLeave[i] = notices[i]
            end
        end
    end

    -- everything to draw, top to bottom, as { text, skin }
    local lines = {}
    local justChanged = changedAt and os.clock() - changedAt < CHANGED
    if option("enabled") and channel and (option("showChannel") or justChanged) then
        table.insert(lines, { channel, channelSkin })
        if justChanged and neighbours and not list then
            table.insert(lines, { neighbours, neighbourSkin })
        end
    end
    if option("enabled") and list then
        for i = 1, math.min(#list.rows, MAX_LIST_ROWS) do
            local selected = i == list.selected
            local skin = (selected or i == list.current) and channelSkin or listSkin
            table.insert(lines, { (selected and "> " or "    ") .. tostring(list.rows[i]), skin })
        end
    end
    for _, name in ipairs(names) do
        table.insert(lines, { name, nameSkin })
    end
    for _, notice in ipairs(joinLeave) do
        table.insert(lines, { notice, noticeSkin })
    end
    -- in windowed mode there must be something to drag
    if #lines == 0 and windowed and option("enabled") then
        table.insert(lines, { "Nobody is speaking", noticeSkin })
    end

    local key = {}
    for i, line in ipairs(lines) do
        key[i] = line[1] .. "\t" .. tostring(line[2])
    end
    key = table.concat(key, "\n")
    if key == lastPaint then
        return
    end
    lastPaint = key

    local count = #lines
    for i, row in ipairs(rows) do
        local line = lines[i]
        if line then
            row:setSkin(line[2])
            row:setText(line[1])
        else
            row:setText("")
        end
        -- setSkin can reset a widget's bounds, so place it afterwards
        row:setBounds(8, (i - 1) * ROW_HEIGHT + 4, WIDTH - 8, ROW_HEIGHT)
    end

    if count == 0 then
        box:setVisible(false)
        window:setSize(0, 0)
    else
        local height = count * ROW_HEIGHT + 8
        box:setVisible(true)
        box:setBounds(0, 0, WIDTH, height)
        window:setSize(WIDTH, height + (windowed and HEADER or 0))
    end
end

local controls = dofile(MOD_FOLDER .. [[Scripts\DCS-Discord-Controls.lua]])

-- Asks the bridge to do something; does nothing until the bridge has been heard from
local function send(command)
    if bridgeIp then
        udp:sendto(JSON:encode({ command = command }), bridgeIp, bridgePort)
    end
end

-- The channel list is part of the overlay, so its keys do nothing while that is turned off
local function sendList(command)
    return function()
        if option("enabled") then
            send(command)
        end
    end
end

controls.actions = {
    toggleList = sendList("list"),
    listPrev = sendList("listPrev"),
    listNext = sendList("listNext"),
    listJoin = sendList("listJoin"),
    nextChannel = function()
        send("next")
    end,
    prevChannel = function()
        send("prev")
    end,
    toggleWindow = function()
        if option("enabled") then
            setWindowed(not windowed)
        end
    end,
}

-- The title bar names the keys bound now, which the player can change in Options > Controls
local function updateTitle()
    local keys = controls.bindingName("toggleWindow")
    local title = keys and ("Discord: " .. keys .. " locks") or "Discord: no key bound"
    if title ~= lastTitle then
        lastTitle = title
        window:setText(title)
    end
end

-- Where the installed app is, or nil if it was not installed by setup
local function appPath()
    local ok, path = pcall(dofile, APP_PATH)
    if not ok or type(path) ~= "string" then
        return
    end
    local file = io.open(path, "rb")
    if file then
        file:close()
        return path
    end
end

-- Starts the app if nothing has been heard from a bridge. First through the dcs-discord: link that
-- setup registers, which opens no console; if that brings nothing, directly.
local function autoStart()
    if heard or launches >= 2 then
        return
    end
    launchAt = launchAt or os.clock() + LAUNCH_AFTER
    if os.clock() < launchAt then
        return
    end

    local path = option("autoStart") and appPath()
    if not path then
        launches = 2 -- turned off, or nothing to start
        return
    end

    launches = launches + 1
    launchAt = os.clock() + LAUNCH_AFTER
    log.write('DCS-Discord', log.INFO, "Starting the DCS-Discord app, attempt " .. launches)
    if launches == 1 and os.open_uri then
        os.open_uri("dcs-discord://start")
    else
        launches = 2
        os.execute('start "" "' .. path .. '" --autostart')
    end
end

local callbacks = {
    onSimulationStart = controls.rebuild,
    onSimulationStop = controls.remove,
}

function callbacks.onSimulationFrame()
    if failed then
        return
    end

    local ok, err = pcall(function()
        if not window then
            createWindow()
            log.write('DCS-Discord', log.INFO, "Overlay created")
        end
        controls.frame()
        updateTitle()
        receive()
        autoStart()
        paint()
    end)

    if not ok then
        failed = true -- don't fill dcs.log with the same error every frame
        log.write('DCS-Discord', log.ERROR, tostring(err))
    end
end

DCS.setUserCallbacks(callbacks)
pcall(dofile, MOD_FOLDER .. 'version.lua') -- written on install
log.write('DCS-Discord', log.INFO, "Loaded version " .. (dcs_discord_version or 'unknown'))
