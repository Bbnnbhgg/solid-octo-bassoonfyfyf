-- Animation Tester. Drop the AnimTester folder into ReplicatedStorage, press Play, press T (or the button at the top).
-- It only runs in Studio: KeyframeSequences can be played without publishing there, and players never see it.
if not game:GetService("RunService"):IsStudio() then
	return
end
if not game:IsLoaded() then
	game.Loaded:Wait()
end
require(script.Parent:WaitForChild("Core"):WaitForChild("App")).start()
