param([int]$Port=8795,[int]$PlannerPort=8781,[switch]$Open)
$ErrorActionPreference='Stop'
$parameters=@('-3.12','-X','utf8',(Join-Path $PSScriptRoot 'start.py'),'--port',"$Port",'--planner-port',"$PlannerPort")
if (!$Open) {$parameters+='--no-browser'}
& py @parameters
exit $LASTEXITCODE
