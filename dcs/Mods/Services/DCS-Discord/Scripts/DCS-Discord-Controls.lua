-- The "DCS-Discord" page in Options > Controls: runs an action when one of its bindings is pressed.
--
-- Adapted from DCS-SRS-ControlsGameGUI.lua of DCS-SimpleRadio Standalone by Ciribob (GPL-3.0),
-- https://github.com/ciribob/DCS-SimpleRadioStandalone. Changed: profile, commands, log name, and
-- bindingName() was added.
--
-- DCS doesn't tell Lua when plugin commands fire. So we read the player's bindings, build an input layer
-- from them, add it to DCS's layer stack and check each frame which commands were pressed.

local lfs = require('lfs')
local log = require('log')

-- Our command numbers, as given in the default.lua files, and the action each one runs.
-- We made the numbers up. They're negative so that they can't be the same as one of DCS's own commands.
local COMMANDS = {
    [-9301] = "toggleWindow",
    [-9302] = "nextChannel",
    [-9303] = "prevChannel",
    [-9304] = "toggleList",
    [-9305] = "listPrev",
    [-9306] = "listNext",
    [-9307] = "listJoin",
    [-9308] = "brighter",
    [-9309] = "dimmer",
    [-9310] = "toggleColors",
}

local PROFILE = 'DCS-Discord' -- also the name of our input layer
local PROFILE_FOLDER = lfs.writedir() .. 'Mods/Services/DCS-Discord/Input'
local CONTROLS_MENU_LAYER = 'InputOptionsView' -- in the stack while the player is in Options > Controls
local RETRY_INTERVAL = 10
local STACK_CHECK_INTERVAL = 1

local Controls = {
    actions = {}, -- by the names in COMMANDS
    bindings = {}, -- what each is bound to, e.g. "LWin+Esc", by the same names
}

local Input, InputData, InputProfiles, InputUtils
local unavailable = false
local inputDataReady = false

local layerBuilt = false
local menuOpen = false
local nextBuild = 0
local nextStackCheck = 0

local function logError(str)
    log.write('DCS-Discord', log.ERROR, str)
end

local function loadInputModules()
    local ok, err = pcall(function()
        InputData     = require('Input.Data')
        InputProfiles = require('Input.ProfileDatabase')
        InputUtils    = require('Input.Utils')
        Input         = require('Input')
    end)
    if not ok then
        unavailable = true
        logError("DCS Controls bindings unavailable: " .. tostring(err))
    end

    -- the default.lua files call _() to translate, which this Lua state may not have
    if _G._ == nil then
        _G._ = function(s) return s end
    end
end

local function loadProfile()
    if InputData.getProfileUnitName and InputData.getProfileUnitName(PROFILE) then
        -- drop DCS's copy so that the player's saved bindings are read again
        InputData.unloadProfile(PROFILE)
        return
    end

    if not inputDataReady then
        InputData.initialize(lfs.writedir() .. 'Config/Input/', './Config/Input/')
        inputDataReady = true
    end
    InputData.createProfile(InputProfiles.createProfileInfo(PROFILE, PROFILE_FOLDER))
end

-- "Reformers" are DCS's name for modifier keys
local function getReformers(names, modifiers)
    if not names then
        return nil
    end

    local reformers = {}
    for _, name in ipairs(names) do
        local modifier = modifiers[name]
        if modifier then
            table.insert(reformers, { key = modifier.event, deviceId = modifier.deviceId })
        end
    end
    return reformers
end

-- "LWin+Esc" for the first usable combo, looking at the keyboard before joysticks
local function describe(combosByDevice)
    local devices = {}
    for deviceName in pairs(combosByDevice) do
        table.insert(devices, deviceName)
    end
    table.sort(devices, function(a, b)
        if (a == 'Keyboard') ~= (b == 'Keyboard') then
            return a == 'Keyboard'
        end
        return a < b
    end)

    for _, deviceName in ipairs(devices) do
        for _, combo in ipairs(combosByDevice[deviceName]) do
            if combo.valid and combo.key then
                local keys = {}
                for _, reformer in ipairs(combo.reformers or {}) do
                    table.insert(keys, reformer)
                end
                table.insert(keys, combo.key)
                return table.concat(keys, '+')
            end
        end
    end
end

-- The keys bound to an action, or nil if it has none
function Controls.bindingName(action)
    return Controls.bindings[action]
end

local function buildLayer()
    loadProfile()

    local commands = InputData.getProfileKeyCommands(PROFILE) or {}
    local modifiers = InputData.getProfileModifiers(PROFILE) or {}

    Input.deleteLayer(PROFILE)
    Input.createLayer(PROFILE)

    for _, modifier in pairs(modifiers) do
        Input.addReformer(PROFILE, modifier.event, modifier.deviceId, modifier.switch)
    end

    Controls.bindings = {}

    for _, command in ipairs(commands) do
        -- DCS can add some of its own shared commands to the profile: skip those
        if COMMANDS[command.down] then
            Controls.bindings[COMMANDS[command.down]] = describe(command.combos or {})
            for deviceName, combos in pairs(command.combos or {}) do
                local deviceId = Input.getDeviceId(deviceName)
                for _, combo in ipairs(combos) do
                    if combo.valid then
                        Input.addKeyCombo(PROFILE,
                            InputUtils.getInputEvent(combo.key), deviceId,
                            getReformers(combo.reformers, modifiers),
                            command.down, command.pressed, command.up, command.cockpit_device_id,
                            command.value_down, command.value_pressed, command.value_up)
                    end
                end
            end
        end
    end

    layerBuilt = true
    nextStackCheck = 0
end

-- Adds our layer to DCS's stack if it isn't there, as DCS drops it when it rebuilds the stack.
-- The stack is left alone while the Controls menu is open.
local function updateStack()
    local stack = Input.getLayerStack() or {}
    local present = false
    menuOpen = false
    for _, layer in ipairs(stack) do
        present = present or layer == PROFILE
        menuOpen = menuOpen or layer == CONTROLS_MENU_LAYER
    end

    if not present and not menuOpen then
        table.insert(stack, PROFILE)
        Input.setLayerStack(stack)
    end
end

local function runPressedActions()
    -- includes DCS's own commands
    for _, input in ipairs(Input.getInputActions() or {}) do
        local action = Controls.actions[COMMANDS[input.action]]
        if action then
            action()
        end
    end
end

-- Builds the layer again on the next frame, from the player's latest bindings
function Controls.rebuild()
    layerBuilt = false
    nextBuild = 0
end

-- Takes our layer out of DCS's stack. The next frame builds it again.
function Controls.remove()
    if layerBuilt then
        pcall(function()
            local stack = {}
            for _, layer in ipairs(Input.getLayerStack() or {}) do
                if layer ~= PROFILE then
                    table.insert(stack, layer)
                end
            end
            Input.setLayerStack(stack)
            Input.deleteLayer(PROFILE)
        end)
    end
    Controls.rebuild()
end

function Controls.frame()
    if not Input and not unavailable then
        loadInputModules()
    end
    if unavailable then
        return
    end

    local now = os.clock()

    if not layerBuilt then
        if now < nextBuild then
            return
        end

        local ok, err = pcall(buildLayer)
        if not ok then
            nextBuild = now + RETRY_INTERVAL
            logError("Couldn't read the DCS Controls bindings: " .. tostring(err))
            return
        end
    end

    if now >= nextStackCheck then
        nextStackCheck = now + STACK_CHECK_INTERVAL

        local menuWasOpen = menuOpen
        local ok, err = pcall(updateStack)
        if not ok then
            Controls.rebuild()
            nextBuild = now + RETRY_INTERVAL
            logError("Couldn't add the DCS Controls bindings: " .. tostring(err))
            return
        end

        if menuWasOpen and not menuOpen then
            Controls.rebuild() -- the player may have changed the bindings
            return
        end
    end

    if not menuOpen then
        runPressedActions()
    end
end

return Controls
