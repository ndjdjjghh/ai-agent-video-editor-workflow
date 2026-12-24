-- Becomes "My Video Editor.app". Setup.command makes the app on your own Mac from this text.
-- Open: starts the private website and shows it in your browser. Quit: stops it. It does nothing else.
on site(what)
	set f to (POSIX path of (path to home folder)) & "VideoEditorWebsite/app/mac/site.sh"
	return do shell script "/bin/bash " & quoted form of f & " " & what
end site

on openSite()
	try
		site("start")
	on error message
		activate
		display dialog message with title "My Video Editor" buttons {"OK"} default button 1 with icon caution
	end try
end openSite

on run
	openSite()
end run

on reopen
	openSite()
end reopen

on quit
	set working to ""
	try
		set working to site("busy")
	end try
	if working is not "" then
		set answer to "Keep working"
		try
			activate
			set answer to button returned of (display dialog working with title "My Video Editor" buttons {"Stop", "Keep working"} default button 2 with icon caution giving up after 60)
		end try
		if answer is not "Stop" then return
	end if
	try
		site("stop")
	end try
	continue quit
end quit
