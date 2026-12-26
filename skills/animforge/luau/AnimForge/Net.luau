--[[ Net: the one RemoteEvent (ReplicatedStorage.AnimForge.Remote) that lets every client hear and see a play.

  The animation itself replicates through the Animator; sounds and VFX are client-only, so a play is announced:
    client -> server  ("play", n, bundle, speed, loop, theme) | ("adjust", n, speed, position) | ("stop", n)
                      only for the client's OWN character; n = the client's play counter
    server -> clients ("follow", key, character, bundle, serverStart, speed, loop, theme) | ("adjust", key, speed, serverTime, position)
                      | ("stop", key) | ("impact", character, bundle, position)     key = "<UserId>:<n>" for client plays, "S<n>" for the server's
  The server trusts nothing: a client can only announce plays on its own character, of bundles that exist, with a finite speed
  0..10, at most RATE messages a second (BURST at once); the start time is the server's clock, never the client's.
]]
local Players = game:GetService("Players")

local Recipes = require(script.Parent.Recipes)

local Net = {}
Net.RATE, Net.BURST, Net.MAX_SPEED = 15, 30, 10

local function finite(x, lo, hi)
	return type(x) == "number" and x == x and x >= lo and x <= hi
end
Net.finite = finite

function Net.server(root, bundleExists)
	local remote = root:FindFirstChild("Remote")
	if not remote then
		remote = Instance.new("RemoteEvent")
		remote.Name = "Remote"
		remote.Parent = root
	end
	local buckets = {}
	Players.PlayerRemoving:Connect(function(player)
		buckets[player] = nil
	end)
	local function allow(player)
		local t = os.clock()
		local b = buckets[player]
		if not b then
			b = { tokens = Net.BURST, at = t }
			buckets[player] = b
		end
		b.tokens = math.min(Net.BURST, b.tokens + (t - b.at) * Net.RATE)
		b.at = t
		if b.tokens < 1 then
			return false
		end
		b.tokens -= 1
		return true
	end
	local function others(player, ...)
		for _, p in Players:GetPlayers() do
			if p ~= player then
				remote:FireClient(p, ...)
			end
		end
	end
	remote.OnServerEvent:Connect(function(player, what, n, a, b, c, d)
		if type(what) ~= "string" or type(n) ~= "number" then
			return
		end
		if not allow(player) or not finite(n, 0, 2 ^ 31) or n ~= math.floor(n) then
			return
		end
		local key = player.UserId .. ":" .. n
		if what == "play" then
			local character = player.Character
			if type(a) ~= "string" or #a > 100 or type(b) ~= "number" or not finite(b, 0, Net.MAX_SPEED) then
				return
			end
			if c ~= nil and type(c) ~= "boolean" then
				return
			end
			if d ~= nil and (type(d) ~= "string" or not Recipes.Themes[d]) then
				return
			end
			if not character or not character.Parent or not bundleExists(a) then
				return
			end
			others(player, "follow", key, character, a, workspace:GetServerTimeNow(), b, c, d)
		elseif what == "adjust" then
			if type(a) == "number" and type(b) == "number" and finite(a, 0, Net.MAX_SPEED) and finite(b, 0, 3600) then
				others(player, "adjust", key, a, workspace:GetServerTimeNow(), b)
			end
		elseif what == "stop" then
			others(player, "stop", key)
		end
	end)
	return remote
end

-- client: listen to the server's announcements; handlers = { follow = fn, adjust = fn, stop = fn }
function Net.client(root, handlers)
	local remote = root:WaitForChild("Remote", 15)
	if not (remote and remote:IsA("RemoteEvent")) then
		warn("[AnimForge] no ReplicatedStorage.AnimForge.Remote: is AnimForge.Start() running on the server? Other players"
			.. " will not hear this client's sounds")
		return nil
	end
	remote.OnClientEvent:Connect(function(what, ...)
		local fn = handlers[what]
		if fn then
			fn(...)
		end
	end)
	return remote
end

return Net
