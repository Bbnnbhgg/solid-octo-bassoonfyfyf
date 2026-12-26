-- Small helpers shared by the tester's modules.
local Util = {}

export type Signal = { Connect: (any, (...any) -> ()) -> () -> (), Fire: (any, ...any) -> () }

-- A minimal event. Connect returns the function that disconnects.
function Util.signal(): Signal
	local list = {}
	return {
		Connect = function(_, fn)
			local entry = { fn }
			table.insert(list, entry)
			return function()
				local i = table.find(list, entry)
				if i then
					table.remove(list, i)
				end
			end
		end,
		Fire = function(_, ...)
			for _, entry in table.clone(list) do
				task.spawn(entry[1], ...)
			end
		end,
	}
end

function Util.make(class: string, props: { [string]: any }?, children: { Instance }?): any
	local obj = Instance.new(class)
	local parent
	for k, v in props or {} do
		if k == "Parent" then
			parent = v
		else
			(obj :: any)[k] = v
		end
	end
	for _, c in children or {} do
		c.Parent = obj
	end
	if parent then
		obj.Parent = parent
	end
	return obj
end

return Util
