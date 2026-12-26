-- Timeline: fires a bundle's markers by the clock, for plays that have no AnimationTrack here: other clients following a play
-- (their animation arrives through the Animator; this keeps the sounds and VFX in time with it) and the server's own plays in
-- Studio without uploaded ids. Times are server times (workspace:GetServerTimeNow), so every client lands on the same beat.
local RunService = game:GetService("RunService")

local Timeline = {}
Timeline.__index = Timeline

local active = {}
local connection = nil

local function now()
	return workspace:GetServerTimeNow()
end

local function step()
	local t = now()
	local list = {}
	for timeline in active do
		table.insert(list, timeline)
	end
	for _, timeline in list do
		timeline:_step(t)
	end
	if next(active) == nil and connection then
		connection:Disconnect()
		connection = nil
	end
end

-- opts: markers {{name, time, value}}, length, loop, speed, start (server time of position 0), late (markers older than this
-- many seconds when it starts are skipped: a late join never plays a burst of stale sounds)
function Timeline.new(opts, onMarker, onEnd)
	local self = setmetatable({
		markers = opts.markers or {}, length = math.max(opts.length or 0, 1 / 60), loop = opts.loop == true,
		speed = opts.speed or 1, baseTime = opts.start or now(), basePos = 0,
		onMarker = onMarker, onEnd = onEnd, done = false,
	}, Timeline)
	local pos = self:position(now())
	self.last = math.max(pos - (opts.late or 0.2) * math.max(self.speed, 0), 0) - 1e-6
	active[self] = true
	if not connection then
		connection = RunService.Heartbeat:Connect(step)
	end
	return self
end

-- unwrapped position (seconds of animation, growing past the length when looping)
function Timeline:position(t)
	return self.basePos + ((t or now()) - self.baseTime) * self.speed
end

-- where the animation is now, 0..length
function Timeline:timePosition()
	local pos = self:position()
	if self.loop then
		return pos % self.length
	end
	return math.clamp(pos, 0, self.length)
end

function Timeline:_fire(a, b)
	local length = self.length
	local first, last = 0, 0
	if self.loop then
		first, last = math.floor(a / length), math.floor(b / length)
		first = math.max(first, last - 2)
	end
	for cycle = first, last do
		for _, m in self.markers do
			local t = cycle * length + m.time
			if t > a and t <= b and not self.done then
				self.onMarker(m.name, m.value or "")
			end
		end
	end
end

function Timeline:_step(t)
	if self.done then
		return
	end
	local pos = self:position(t)
	if not self.loop and pos >= self.length then
		self:_fire(self.last, self.length)
		self:finish("finished")
		return
	end
	if pos > self.last then
		self:_fire(self.last, pos)
		self.last = pos
	end
end

-- new speed from server time `at`; position (0..length, optional) re-syncs to where the owner's track is
function Timeline:adjust(speed, at, position)
	at = at or now()
	local current = self:position(at)
	if type(position) == "number" then
		if self.loop then
			local base = math.floor(current / self.length) * self.length + position
			if base < current - self.length / 2 then
				base += self.length
			elseif base > current + self.length / 2 then
				base -= self.length
			end
			current = base
		else
			current = position
		end
	end
	self.basePos, self.baseTime, self.speed = current, at, speed
	if current < self.last then
		self.last = current
	end
end

function Timeline:finish(reason)
	if self.done then
		return
	end
	self.done = true
	active[self] = nil
	if self.onEnd then
		self.onEnd(reason)
	end
end

function Timeline:stop()
	self.done = true
	active[self] = nil
end

return Timeline
