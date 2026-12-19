# Desktop session hooks

- Identify the user, machine and graphical session. Check whether a shared home directory would also enable the hook on other machines. Confirm how to disable the hook and restore the previous session settings.
- Define the intended transition and a similar event that must not trigger the action. For example, an unlock hook must not run merely because a display wakes. If the signal cannot distinguish those events, stop and clarify the requirement.
- Preserve the approved command order, delays, retry count and failure behavior. One listener invocation with retries is different from multiple listeners firing. Do not change authentication policy to work around an ambiguous signal.
- Run with the least privileges needed in the intended user session. Use absolute paths. Check the owner and write permissions of the launcher, executable, interpreter, resolved link targets and parent directories. Stop if an untrusted user can replace any component. Keep credentials out of scripts, launch entries and arguments.
- After approval, test the listener in isolation. Check positive and negative cases, invocation count and visible result. Document and test how to disable and remove it and restore prior settings in isolation.
- A test does not authorize persistence. Obtain explicit approval for the user, devices, trigger and autostart mechanism before enabling it. Verify at the next authorized login; manual startup does not test autostart. Do not force a logout.
