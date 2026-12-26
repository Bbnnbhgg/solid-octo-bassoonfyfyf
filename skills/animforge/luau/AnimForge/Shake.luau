-- Shake: camera shake on the local camera (clients only). Strong on the marker, then decaying; deterministic (summed sines,
-- no randomness during playback). The offset of the last frame is taken off before the camera scripts run and the new one
-- is put on after them, so it never builds up, whatever camera script the game uses.
local RunService = game:GetService("RunService")

local Shake = { MaxDegrees = 4 }

local shakes = {}
local applied = CFrame.identity
local bound = false
local count = 0

local function wave(t, frequency, phase)
	local w = t * frequency * math.pi * 2
	return math.sin(w + phase) * 0.6 + math.sin(w * 2.13 + phase * 1.7) * 0.3 + math.sin(w * 3.71 + phase * 0.7) * 0.1
end

local function offset(now)
	local x, y, z = 0, 0, 0
	for i = #shakes, 1, -1 do
		local s = shakes[i]
		local age = now - s.start
		if age >= s.duration then
			table.remove(shakes, i)
		else
			local a = s.strength * math.exp(-age / s.decay) * (1 - age / s.duration)
			x += wave(age, s.frequency, s.phase) * a
			y += wave(age, s.frequency, s.phase + 2.1) * a
			z += wave(age, s.frequency * 0.7, s.phase + 4.2) * a * 0.5
		end
	end
	local m = Shake.MaxDegrees
	return CFrame.Angles(math.rad(math.clamp(x, -m, m)), math.rad(math.clamp(y, -m, m)), math.rad(math.clamp(z, -m, m)))
end

local function bind()
	if bound then
		return
	end
	bound = true
	RunService:BindToRenderStep("AnimForgeShakeUndo", Enum.RenderPriority.First.Value, function()
		local camera = workspace.CurrentCamera
		if camera and applied ~= CFrame.identity then
			camera.CFrame = camera.CFrame * applied:Inverse()
		end
		applied = CFrame.identity
	end)
	RunService:BindToRenderStep("AnimForgeShake", Enum.RenderPriority.Camera.Value + 1, function()
		local camera = workspace.CurrentCamera
		if not camera or #shakes == 0 then
			return
		end
		local o = offset(os.clock())
		camera.CFrame = camera.CFrame * o
		applied = o
	end)
end

-- strength ~ degrees of camera turn at the start; duration seconds; decay seconds (e-folding); frequency Hz
function Shake.add(strength, duration, decay, frequency)
	if not RunService:IsClient() or type(strength) ~= "number" or strength <= 0 then
		return
	end
	bind()
	count += 1
	table.insert(shakes, {
		strength = math.min(strength, Shake.MaxDegrees), duration = math.max(duration or 0.35, 0.05),
		decay = math.max(decay or 0.09, 0.01), frequency = frequency or 18, start = os.clock(), phase = (count * 1.37) % 6.28,
	})
end

function Shake.clear()
	table.clear(shakes)
end

return Shake
