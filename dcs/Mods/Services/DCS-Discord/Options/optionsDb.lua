local DbOption = require("Options.DbOption")

return {
    enabled  = DbOption.new():setValue(true):checkbox(),
    showSelf = DbOption.new():setValue(true):checkbox(),
    showJoinLeave = DbOption.new():setValue(true):checkbox(),
    showChannel = DbOption.new():setValue(true):checkbox(),
    autoStart = DbOption.new():setValue(true):checkbox(),
}
