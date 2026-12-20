-- Counts distinct pages read today and writes them for the Kindle dashboard.
local LuaSettings = require("luasettings")
local WidgetContainer = require("ui/widget/container/widgetcontainer")

local DIR = "/mnt/us/dashboard"

local function today()
    -- the dashboard's UTC offset (the Kindle's own zone rules are out of date)
    local off = -420
    local f = io.open(DIR .. "/live/manifest.txt", "r")
    if f then
        for line in f:lines() do
            local v = line:match("^utc_offset_min=(%-?%d+)")
            if v then off = tonumber(v) end
        end
        f:close()
    end
    return os.date("!%Y-%m-%d", os.time() + off * 60)
end

local PageGoal = WidgetContainer:extend{ name = "pagegoal", is_doc_only = true }

function PageGoal:init()
    self.opened = false
    local ok, store = pcall(LuaSettings.open, LuaSettings, DIR .. "/pagegoal.lua")
    if ok then self.store = store end
end

function PageGoal:onPageUpdate(pageno)
    if not self.opened then self.opened = true; return end  -- opening a book is not reading
    if not pageno or not self.store or not self.ui or not self.ui.document then return end
    pcall(function()
        local day = today()
        local data = self.store:readSetting("data") or {}
        if data.day ~= day then data = { day = day, keys = {}, count = 0 } end
        local key = tostring(self.ui.document.file) .. "#" .. tostring(pageno)
        if not data.keys[key] then
            data.keys[key] = true
            data.count = (data.count or 0) + 1
            self.store:saveSetting("data", data)
            self.store:flush()
            local f = io.open(DIR .. "/pages_today.txt", "w")
            if f then f:write(day .. " " .. data.count .. "\n"); f:close() end
        end
    end)
end

return PageGoal
