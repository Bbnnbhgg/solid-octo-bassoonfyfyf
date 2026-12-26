-- Server half of the Animation Tester: only needed by extensions that bring a Server module (see API.md). Studio only.
if not game:GetService("RunService"):IsStudio() then
	return
end
local event, call = Instance.new("RemoteEvent"), Instance.new("RemoteFunction")
event.Name, call.Name = "Event", "Function"

local handlers: { [string]: (Player, ...any) -> ...any } = {}
local server = {}
function server.On(name: string, fn)
	handlers[name] = fn
end
function server.Fire(player: Player, name: string, ...)
	event:FireClient(player, name, ...)
end
local function handle(player: Player, name: any, ...)
	local fn = handlers[name]
	if fn then
		return fn(player, ...)
	end
	return nil
end
event.OnServerEvent:Connect(handle)
call.OnServerInvoke = handle

for _, module in script.Parent:WaitForChild("Extensions"):GetChildren() do
	local half = module:FindFirstChild("Server")
	if half and half:IsA("ModuleScript") then
		task.spawn(function()
			local ok, err = xpcall(function()
				require(half).Init(server)
			end, debug.traceback)
			if not ok then
				warn(("[AnimTester] server half of %s: %s"):format(module.Name, tostring(err)))
			end
		end)
	end
end

local remotes = Instance.new("Folder")
remotes.Name = "Remotes"
event.Parent, call.Parent = remotes, remotes
remotes.Parent = script.Parent
