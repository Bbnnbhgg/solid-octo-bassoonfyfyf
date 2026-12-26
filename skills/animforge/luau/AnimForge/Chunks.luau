--[[ Chunks: solid pieces of an effect (clients only): rock chips that fly and fall, and a crater of ground blocks that pop up
  round a slam and sink again. Small anchored Parts from a pool, moved by formula (no physics, no collisions, no network), in the
  colour and material of the ground they come from. Their paths come from a seeded Random when the pool is made.
]]
local RunService = game:GetService("RunService")

local Chunks = {}

local GRAVITY = 90
local pools = {} -- [layer] = { parts, plan, next }
local moving = {} -- { part = , step = function(t) -> alive }
local connection = nil
local folder = nil

local function stage()
	if not folder or not folder.Parent then
		folder = Instance.new("Folder")
		folder.Name = "AnimForgeChunks"
		folder.Parent = workspace
	end
	return folder
end

------------------------------------------------------------------------------------------------ the ground
-- what is under a point (studs above it are looked at too): { Position, Normal, Color, Material }, or nil over a void
function Chunks.ground(position, character)
	local params = RaycastParams.new()
	params.FilterType = Enum.RaycastFilterType.Exclude
	local skip = { character }
	for _, name in { "AnimForgeVFX", "AnimForgeChunks" } do
		local f = workspace:FindFirstChild(name)
		if f then
			table.insert(skip, f)
		end
	end
	params.FilterDescendantsInstances = skip
	params.RespectCanCollide = true
	local hit = workspace:Raycast(position + Vector3.new(0, 2, 0), Vector3.new(0, -14, 0), params)
	if not hit then
		return nil
	end
	local colour = hit.Instance.Color
	if hit.Instance:IsA("Terrain") then
		local ok, c = pcall(function()
			return workspace.Terrain:GetMaterialColor(hit.Material)
		end)
		if ok then
			colour = c
		end
	end
	return { Position = hit.Position, Normal = hit.Normal, Color = colour, Material = hit.Material }
end

------------------------------------------------------------------------------------------------ pool
local function part(name)
	local p = Instance.new("Part")
	p.Name = name
	p.Anchored, p.CanCollide, p.CanQuery, p.CanTouch, p.CastShadow = true, false, false, false, false
	p.TopSurface, p.BottomSurface = Enum.SurfaceType.Smooth, Enum.SurfaceType.Smooth
	p.Transparency = 1
	p.CFrame = CFrame.new(0, -1000, 0)
	p.Parent = stage()
	return p
end

function Chunks.prepare(layer)
	local pool = pools[layer]
	if pool and pool.parts[1] and pool.parts[1].Parent then
		return pool
	end
	local n = layer.chunks or layer.crater
	local rng = Random.new(n * 7 + 3)
	pool = { parts = {}, plan = {}, token = {} }
	for i = 1, n do
		pool.parts[i] = part(layer.name)
		pool.token[i] = 0
		local size = rng:NextNumber(layer.size[1], layer.size[2])
		local spin = CFrame.Angles(rng:NextNumber(-3, 3), rng:NextNumber(-3, 3), rng:NextNumber(-3, 3))
		local angle = (i - 1 + rng:NextNumber(-0.3, 0.3)) / n * math.pi * 2
		pool.plan[i] = {
			size = Vector3.new(size, size * rng:NextNumber(0.6, 1), size * rng:NextNumber(0.7, 1.1)),
			angle = angle, turn = spin, axis = rng:NextUnitVector(), rate = rng:NextNumber(4, 14), roll = rng:NextNumber(0, 1),
			late = rng:NextNumber(0, 0.05), shade = rng:NextNumber(0.72, 1.02), tilt = rng:NextNumber(0.35, 0.75),
			push = layer.speed and rng:NextNumber(layer.speed[1], layer.speed[2]) or 0, lift = rng:NextNumber(0.5, 1),
		}
	end
	pools[layer] = pool
	return pool
end

local function frame()
	local now = os.clock()
	for i = #moving, 1, -1 do
		local m = moving[i]
		if not m.step((now - m.start) * m.scale) then
			table.remove(moving, i)
		end
	end
	if #moving == 0 and connection then
		connection:Disconnect()
		connection = nil
	end
end

local function run(step, scale)
	table.insert(moving, { step = step, start = os.clock(), scale = scale })
	if not connection then
		connection = RunService.RenderStepped:Connect(frame)
	end
end

local function paint(p, ground, shade)
	local colour = ground and ground.Color or Color3.fromRGB(150, 142, 132)
	p.Color = Color3.new(math.min(colour.R * shade, 1), math.min(colour.G * shade, 1), math.min(colour.B * shade, 1))
	p.Material = ground and ground.Material ~= Enum.Material.Water and ground.Material or Enum.Material.SmoothPlastic
	p.Transparency = 0
end

local function hide(p)
	p.Transparency = 1
	p.CFrame = CFrame.new(0, -1000, 0)
end

-- the chips fly off the effect's up axis and fall; they stop at the ground's height and shrink away
local function throw(layer, pool, cframe, s, ground, count, scale)
	local floor = ground and ground.Position.Y or cframe.Position.Y - 6
	for i, p in pool.parts do
		if i > count then
			break
		end
		local plan = pool.plan[i]
		pool.token[i] += 1
		local token = pool.token[i]
		local side = cframe.RightVector * math.cos(plan.angle) + cframe.LookVector * math.sin(plan.angle)
		local up = cframe.UpVector:Lerp(Vector3.yAxis, 0.5)
		local velocity = (side * (1 - layer.up * plan.lift) + up * layer.up * plan.lift * 1.3) * plan.push * math.sqrt(s)
		local from, size = cframe.Position + side * 0.3 * s, plan.size * s
		local rested = nil
		paint(p, ground, plan.shade)
		p.Size = size
		run(function(t)
			if pool.token[i] ~= token then
				return false
			end
			if t >= layer.life then
				hide(p)
				return false
			end
			local at = from + velocity * t - Vector3.yAxis * (GRAVITY / 2 * t * t)
			local turn = plan.turn * CFrame.fromAxisAngle(plan.axis, plan.rate * t)
			if rested or at.Y < floor + size.Y / 2 and t > 0.05 then
				rested = rested or CFrame.new(at.X, floor + size.Y / 2, at.Z) * CFrame.Angles(0, plan.roll * 6, 0)
				p.CFrame = rested
			else
				p.CFrame = CFrame.new(at) * turn
			end
			local left = (layer.life - t) / 0.25
			if left < 1 then
				p.Size = size * math.max(left, 0.05)
			end
			return true
		end, scale)
	end
end

local function backOut(x)
	local c = 1.9
	return 1 + (c + 1) * (x - 1) ^ 3 + c * (x - 1) ^ 2
end

-- blocks of the ground tip up in a circle, stay a moment and sink again
local function crater(layer, pool, cframe, s, ground, scale)
	if not ground then
		return
	end
	local y = Vector3.yAxis * ground.Position.Y
	local middle = Vector3.new(cframe.Position.X, 0, cframe.Position.Z) + y
	for i, p in pool.parts do
		local plan = pool.plan[i]
		pool.token[i] += 1
		local token = pool.token[i]
		local out = Vector3.new(math.cos(plan.angle), 0, math.sin(plan.angle))
		local size = Vector3.new(plan.size.X * 1.25, plan.size.Y * 0.8, plan.size.Z * 1.1) * s
		local rest = CFrame.lookAt(middle + out * layer.radius * s * (0.9 + plan.roll * 0.25), middle) * CFrame.Angles(plan.tilt, 0, (plan.roll - 0.5) * 0.7)
		local depth = size.Y * 1.3 + size.Z * 0.5
		paint(p, ground, plan.shade * 0.94)
		p.Size = size
		local total = plan.late + 0.12 + layer.hold + 0.45
		run(function(t)
			if pool.token[i] ~= token then
				return false
			end
			if t >= total then
				hide(p)
				return false
			end
			local up = math.clamp((t - plan.late) / 0.12, 0, 1)
			up = up <= 0 and 0 or backOut(up)
			local sink = math.clamp((t - plan.late - 0.12 - layer.hold) / 0.45, 0, 1)
			p.CFrame = rest + Vector3.yAxis * (depth * (up - 1 - sink * sink) + size.Y * 0.12)
			return true
		end, scale)
	end
end

function Chunks.play(layer, cframe, s, ground, share, scale)
	local pool = Chunks.prepare(layer)
	if layer.chunks then
		throw(layer, pool, cframe, s, ground, math.max(1, math.round(layer.chunks * share)), scale or 1)
	else
		crater(layer, pool, cframe, s, ground, scale or 1)
	end
end

return Chunks
