-- The down numbers are our own command numbers: see DCS-Discord-Controls.lua.
return {
keyCommands = {
{combos = {{key = 'Esc', reformers = {'LWin'}}}, down = -9301, name = _("Overlay: windowed (movable) / transparent"), category = _("Discord Overlay")},
{combos = {{key = 'PageUp', reformers = {'LWin', 'RAlt'}}}, down = -9305, name = _("Channel list: up"), category = _("Discord Overlay")},
{combos = {{key = 'PageDown', reformers = {'LWin', 'RAlt'}}}, down = -9306, name = _("Channel list: down"), category = _("Discord Overlay")},
{combos = {{key = 'Home', reformers = {'LWin', 'RAlt'}}}, down = -9307, name = _("Channel list: open / select"), category = _("Discord Overlay")},
{combos = {{key = 'Back', reformers = {'LWin', 'RAlt'}}}, down = -9311, name = _("Channel list: back to servers"), category = _("Discord Overlay")},
{combos = {{key = 'End', reformers = {'LWin', 'RAlt'}}}, down = -9312, name = _("Channel list: disconnect"), category = _("Discord Overlay")},
{combos = {{key = '=', reformers = {'LWin', 'RAlt'}}}, down = -9308, name = _("Overlay: brighter text"), category = _("Discord Overlay")},
{combos = {{key = '-', reformers = {'LWin', 'RAlt'}}}, down = -9309, name = _("Overlay: dimmer text"), category = _("Discord Overlay")},
{combos = {{key = '\\', reformers = {'LWin', 'RAlt'}}}, down = -9310, name = _("Overlay: primary / secondary color"), category = _("Discord Overlay")},
},
}
