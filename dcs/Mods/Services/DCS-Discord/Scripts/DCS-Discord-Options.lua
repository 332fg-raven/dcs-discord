-- The text shadow checkbox and two color rows on the Options page: "#rrggbb", a sample and DCS's own
-- color picker. These settings live in settings.ini; DCS-Discord-Colors.lua passes them to and from the bridge.
-- What is picked here is saved by the dialog's OK button and dropped by Cancel.

local ColorSelector = require('me_select_color') -- the mission editor's picker
local SkinUtils     = require('SkinUtils')
local Static        = require('Static')
local HorzSlider    = require('HorzSlider')
local UpdateManager = require('UpdateManager')
local log           = require('log')
local lfs           = require('lfs')

package.path  = package.path .. ";.\\LuaSocket\\?.lua;"
package.cpath = package.cpath .. ";.\\LuaSocket\\?.dll;"

local socket = require('socket')
local JSON   = loadfile("Scripts\\JSON.lua")()
local colors = dofile(lfs.writedir() .. [[Mods\Services\DCS-Discord\Scripts\DCS-Discord-Colors.lua]])

local SETS = { "primary", "secondary" }
local PICKER_X, PICKER_Y = 640, 80
-- shown as the picker's swatches, in place of DCS's own
local SWATCHES = {
    { "ffffff", "879be1", "00ffff", "40ff40", "00c000" },
    { "ffff00", "ffb000", "ff8000", "ff4040", "000000" },
}

local page -- the widgets of the page now shown, and what is being edited
local staged = {} -- "primary" / "secondary" -> color picked, "shadow" -> on or off, until OK or Cancel
local hooked = false
local udp, bridgeIp, bridgePort -- the address is kept, so that OK can send after the page is left

local Options = {}

local function toRgb(color)
    return tonumber(color:sub(1, 2), 16), tonumber(color:sub(3, 4), 16), tonumber(color:sub(5, 6), 16)
end

-- A row's color: as picked just now, else as settings.ini has it
local function current(which)
    return staged[which] or colors.get(which)
end

-- A mission's overlay holds the port and does the talking; without one, this page has to
local function listen()
    if udp then
        return
    end
    local sock = socket.udp()
    if sock:setsockname("127.0.0.1", colors.PORT) then
        sock:settimeout(0)
        udp = sock
    else
        sock:close()
    end
end

local function talk()
    listen()
    if not udp then
        return
    end
    for _ = 1, 50 do
        local data, ip, port = udp:receivefrom()
        if not data then
            break
        end
        local ok, packet = pcall(function() return JSON:decode(data) end)
        if ok and type(packet) == "table" and type(packet.speaking) == "table" then
            bridgeIp, bridgePort = ip, port
            colors.heard(packet)
        end
    end
    colors.send(udp, bridgeIp, bridgePort)
end

local function hangUp()
    if udp then
        udp:close()
        udp = nil
    end
end

-- DCS doesn't tell a plugin which button closed the dialog, so the two functions they call are
-- wrapped. OK calls saveChanges; Cancel calls undoChanges and then saveChanges.
local function hookButtons()
    if hooked then
        return
    end
    local controller = require('Options.Controller')
    local save, undo = controller.saveChanges, controller.undoChanges

    controller.undoChanges = function(...)
        staged = {}
        return undo(...)
    end
    controller.saveChanges = function(...)
        local ok, err = pcall(function()
            for _, which in ipairs(SETS) do
                if staged[which] and staged[which] ~= colors.get(which) then
                    colors.pick(which, staged[which])
                end
            end
            if staged.shadow ~= nil and staged.shadow ~= colors.shadow() then
                colors.pickShadow(staged.shadow)
            end
            staged = {}
            listen()
            colors.send(udp, bridgeIp, bridgePort)
            hangUp()
        end)
        if not ok then
            log.write('DCS-Discord', log.ERROR, tostring(err))
        end
        return save(...)
    end
    hooked = true
end

-- Starts brightness again from a color just chosen
local function rebase(picker, color)
    picker.base = color
    picker.brightness:setValue(0)
    picker.percent:setText("0%")
end

-- Shows a color in the picker without that counting as a pick
local function preset(picker, color)
    picker.selector:setCallback(nil)
    local r, g, b = toRgb(color)
    picker.selector:setColor(r, g, b, 255)
    picker.selector:setCallback(picker.onPick)
    rebase(picker, color)
end

local function addSwatches(selector)
    local panel = selector:getPanel().panelColorButtons
    panel:removeAllWidgets()
    local width, height = panel:getSize()
    local w, h = width / #SWATCHES[1], height / #SWATCHES
    local seed = selector.buttonColorSeed
    for i, row in ipairs(SWATCHES) do
        for j, color in ipairs(row) do
            local button = seed:clone()
            button:setBounds(w * (j - 1), h * (i - 1), w, h)
            panel:insertWidget(button)
            button:setSkin(SkinUtils.setButtonColor("0x" .. color .. "ff", seed:getSkin()))
            button:addChangeCallback(function()
                local r, g, b = toRgb(color)
                selector:setColor(r, g, b, 255)
                selector.callback(r, g, b, 255)
            end)
        end
    end
end

-- From -100, black, through 0, the color as picked, to 100, white
local function shade(color, brightness)
    local parts = { toRgb(color) }
    for i, part in ipairs(parts) do
        local toward = brightness > 0 and 255 or 0
        parts[i] = math.floor(part + (toward - part) * math.abs(brightness) / 100 + 0.5)
    end
    return string.format("%02x%02x%02x", unpack(parts))
end

-- The overlay's text is opaque, so the picker's "A" row is used for brightness instead
local function addBrightness(picker, panel)
    local slider = HorzSlider.new()
    slider:setSkin(panel.sliderAlpha:getSkin())
    slider:setBounds(panel.sliderAlpha:getBounds())
    slider:setRange(-100, 100)
    panel:insertWidget(slider)

    local percent = Static.new()
    percent:setBounds(panel.spinBoxAlpha:getBounds())
    panel:insertWidget(percent)

    panel.sliderAlpha:setVisible(false)
    panel.spinBoxAlpha:setVisible(false)
    for i = 5, 10 do
        local label = panel["Static" .. i]
        if label and label:getText() == "A" then
            label:setText("Br")
            percent:setSkin(label:getSkin())
        end
    end

    function slider:onChange()
        local value = math.floor(self:getValue() + 0.5)
        percent:setText((value > 0 and "+" or "") .. value .. "%")
        if picker.which and picker.base then
            local color = shade(picker.base, value)
            staged[picker.which] = color
            local r, g, b = toRgb(color)
            picker.selector:setColor(r, g, b, 255) -- which doesn't count as a pick
        end
    end
    picker.brightness, picker.percent = slider, percent
end

local function createPicker(container)
    local picker = { selector = ColorSelector.new() }
    local panel = picker.selector:getPanel()
    addBrightness(picker, panel)
    addSwatches(picker.selector)
    local width, height = panel:getSize()
    panel:setBounds(PICKER_X, PICKER_Y, width, height)
    panel:setVisible(false)
    container:insertWidget(panel)
    return picker
end

local function refreshRow(row)
    local mark = colors.inUse() == row.which and ">" or ""
    if row.marked ~= mark then
        row.marked = mark
        row.mark:setText(mark)
    end

    local color = current(row.which)
    local text = "#" .. color
    if row.written ~= text and not row.hex:getFocused() then
        row.written = text
        row.hex:setText(text)
    end
    if row.shown ~= color then
        row.shown = color
        local skin = row.sample:getSkin()
        skin.skinData.states.released[1].text.color = "0x" .. color .. "ff"
        row.sample:setSkin(skin)
    end
end

local function refreshShadow(checkbox)
    local on = staged.shadow
    if on == nil then
        on = colors.shadow()
    end
    if checkbox:getState() ~= on then
        checkbox:setState(on)
    end
end

-- Takes what was typed into a row, if it is a color
local function commit(row)
    local typed = row.hex:getText()
    if typed == row.written then
        return -- not edited: it may be older than a color picked since
    end
    local color = typed:match("^%s*#?(%x%x%x%x%x%x)%s*$")
    color = color and color:lower()
    if color and color ~= current(row.which) then
        staged[row.which] = color
        local picker = page.picker
        if picker.which == row.which then
            preset(picker, color)
        end
    end
    row.written = "#" .. current(row.which)
    row.hex:setText(row.written)
end

local function bindRow(container, which)
    local row = {
        which = which,
        mark = container[which .. "Mark"],
        hex = container[which .. "Hex"],
        sample = container[which .. "Sample"],
    }

    row.hex:addKeyDownCallback(function(self, key)
        if key == "return" then
            commit(row)
        end
    end)
    row.hex:addFocusCallback(function()
        if not row.hex:getFocused() then
            commit(row)
        end
    end)

    -- the button opens the picker for its row, and closes it again
    container[which .. "Pick"]:addChangeCallback(function()
        local picker = page.picker
        local panel = picker.selector:getPanel()
        if picker.which == which then
            picker.which = nil
            panel:setVisible(false)
            return
        end
        picker.which = which
        preset(picker, current(which))
        panel:setVisible(true)
    end)

    return row
end

local function build(container)
    local built = { picker = createPicker(container), rows = {}, shadow = container.textShadow }
    built.shadow:addChangeCallback(function()
        staged.shadow = built.shadow:getState()
    end)
    built.picker.onPick = function(r, g, b)
        if built.picker.which then
            local color = string.format("%02x%02x%02x", r, g, b)
            staged[built.picker.which] = color
            rebase(built.picker, color)
        end
    end
    for _, which in ipairs(SETS) do
        table.insert(built.rows, bindRow(container, which))
    end
    return built
end

-- The page is being left: by OK, by Cancel, or for another page with the dialog still open
function Options.close()
    if page and page.update then
        UpdateManager.delete(page.update)
        page.update = nil
        for _, row in ipairs(page.rows) do
            commit(row) -- typed, and OK pressed without Enter
        end
    end
    hangUp()
end

function Options.show(container)
    Options.close()

    -- DCS keeps the container, so the widgets are only wired up once
    container.dcsDiscord = container.dcsDiscord or build(container)
    page = container.dcsDiscord
    hookButtons()
    local picker = page.picker
    if picker.which then
        preset(picker, current(picker.which)) -- it may have been canceled
    end

    -- there are no simulation frames in the main menu, so the dialog's own are used
    page.update = function()
        local ok, err = pcall(function()
            talk()
            refreshShadow(page.shadow)
            for _, row in ipairs(page.rows) do
                refreshRow(row)
            end
        end)
        if not ok then
            log.write('DCS-Discord', log.ERROR, tostring(err))
            return true -- stop, rather than log the same error every frame
        end
    end
    UpdateManager.add(page.update)
end

return Options
