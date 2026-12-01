on open theFiles
	set launcher to (POSIX path of (path to home folder)) & "Library/Application Support/SaveBack/open_in_blender.sh"
	repeat with f in theFiles
		set p to POSIX path of f
		do shell script quoted form of launcher & " " & quoted form of p & " > /dev/null 2>&1 &"
	end repeat
end open

on run
	set f to choose file with prompt "Choose a 3D file to open in Blender (Save Back)"
	open {f}
end run
