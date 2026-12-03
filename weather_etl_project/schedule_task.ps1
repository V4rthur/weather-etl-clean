# Registers a daily 09:00 Windows scheduled task that runs run_pipeline.py as the current user.
# The task runs while you are logged on; a missed start runs as soon as possible.
$ErrorActionPreference = 'Stop'
$python = (Get-Command python).Source
$action = New-ScheduledTaskAction -Execute $python -Argument 'run_pipeline.py' -WorkingDirectory $PSScriptRoot
$trigger = New-ScheduledTaskTrigger -Daily -At '09:00'
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName 'WeatherETL Daily' -Action $action -Trigger $trigger -Settings $settings -Force
# Test now:    Start-ScheduledTask -TaskName 'WeatherETL Daily'
# Last result: (Get-ScheduledTaskInfo -TaskName 'WeatherETL Daily').LastTaskResult   (0 = success)
# Remove:      Unregister-ScheduledTask -TaskName 'WeatherETL Daily'
