-- AnimForge, server. Drop the AnimForge folder anywhere in your game: this script moves it to ReplicatedStorage. Is there one already
-- (another move you dropped in before)? Then its moves, tools and effects go in there, and this copy is gone. A folder of that name
-- without the runtime (only your own effects in it, say) gets the runtime of this copy too.
local ReplicatedStorage = game:GetService("ReplicatedStorage")

local here = script.Parent
local home = ReplicatedStorage:FindFirstChild("AnimForge")
if home and home ~= here then
	local bare = not home:FindFirstChild("Runtime")
	for _, name in { "Bundles", "Props", "VFX", "Pictures", "Runtime" } do
		local from, to = here:FindFirstChild(name), home:FindFirstChild(name)
		if from and not to then
			from.Parent = home
		elseif from and name ~= "Runtime" then
			for _, child in from:GetChildren() do
				if not to:FindFirstChild(child.Name) then
					child.Parent = to
				end
			end
		end
	end
	if bare then
		for _, child in here:GetChildren() do
			if child:IsA("BaseScript") and child ~= script then
				child.Parent = home
			end
		end
		require(home:WaitForChild("Runtime")).Start()
	end
	local runtime = home:FindFirstChild("Runtime")
	if not (runtime and runtime:FindFirstChild("Recipes")) then
		warn("[AnimForge] ReplicatedStorage.AnimForge is from an older version without effects. Delete it and drop this file in again.")
	end
	task.wait() -- a script cannot take its own folder away while it is still being put in
	here:Destroy()
	return
end
if here.Parent ~= ReplicatedStorage then
	here.Parent = ReplicatedStorage
end
require(here:WaitForChild("Runtime")).Start()
