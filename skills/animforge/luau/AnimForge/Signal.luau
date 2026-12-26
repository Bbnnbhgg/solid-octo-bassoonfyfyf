-- Signal: a small pure-Luau signal. Connect / Once / Wait / Fire / DisconnectAll; every handler runs in its own thread,
-- so a handler that errors or yields never breaks the others (or the animation that fired it).
local Signal = {}
Signal.__index = Signal

function Signal.new()
	return setmetatable({ _handlers = {} }, Signal)
end

function Signal:Connect(fn)
	local entry = { fn = fn, connected = true }
	table.insert(self._handlers, entry)
	local handlers = self._handlers
	local connection = { Connected = true }
	function connection.Disconnect(conn)
		entry.connected = false
		connection.Connected = false
		local i = table.find(handlers, entry)
		if i then
			table.remove(handlers, i)
		end
	end
	return connection
end

function Signal:Once(fn)
	local connection
	connection = self:Connect(function(...)
		connection:Disconnect()
		fn(...)
	end)
	return connection
end

function Signal:Wait()
	local thread = coroutine.running()
	self:Once(function(...)
		task.spawn(thread, ...)
	end)
	return coroutine.yield()
end

function Signal:Fire(...)
	for _, entry in table.clone(self._handlers) do
		if entry.connected then
			task.spawn(entry.fn, ...)
		end
	end
end

function Signal:DisconnectAll()
	for _, entry in self._handlers do
		entry.connected = false
	end
	table.clear(self._handlers)
end

return Signal
