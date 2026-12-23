[CmdletBinding()]
param(
    [ValidateSet('Snapshot','Watch','Compare')][string]$Mode = 'Watch',
    [string]$TargetPath = 'models\templates\Local-SOT-DWMTJ-Kevin(cover Lingchen).mph',
    [string]$RefPath = 'models\templates\Neel_xSOT_pinning_motion_mesh_fixed_DWMTJ_same_Time.mph',
    [string]$StatePath = 'scripts\.mph_probe_state.json',
    [string]$RefCachePath = 'scripts\.mph_probe_ref.json',
    [ValidateRange(1,2147483647)][int]$PollMs = 1000,
    [ValidateRange(0,2147483647)][int]$DebounceMs = 1500
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.IO.Compression, System.Xml.Linq, System.Web.Extensions

$sections = 'params', 'vars', 'functions', 'couplings', 'geometry', 'physics', 'mesh', 'studies', 'results'
$jsonReader = [System.Web.Script.Serialization.JavaScriptSerializer]::new()
$jsonReader.MaxJsonLength = [int]::MaxValue

function Resolve-FullPath($Path) {
    $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Path)
}

function Get-FileMeta($FullPath) {
    $file = [System.IO.FileInfo]::new($FullPath)
    if (-not $file.Exists) { return }
    [ordered]@{
        file = $file.FullName
        lastWriteTimeUtc = $file.LastWriteTimeUtc.ToString('o')
        length = $file.Length
    }
}

function Test-SameFile($Old, $New) {
    return ($null -ne $Old -and $null -ne $New -and $Old.file -ieq $New.file -and
        $Old.lastWriteTimeUtc -ceq $New.lastWriteTimeUtc -and $Old.length -eq $New.length)
}

function New-OrderedMap {
    return [System.Collections.Specialized.OrderedDictionary]::new([System.StringComparer]::Ordinal)
}

function Get-Attribute($Node, $Name) {
    $attribute = $Node.Attribute($Name)
    if ($null -ne $attribute) { return $attribute.Value }
    return $null
}

function Get-ChildValue($Node, $Name) {
    $child = $Node.Element($Name)
    if ($null -ne $child) { return $child.Value }
    Get-Attribute $Node $Name
}

function Get-ListItems($Node, $List, $Item) {
    foreach ($container in $Node.Elements($List)) { $container.Elements($Item) }
}

function Get-Selection($Node) {
    $entries = @(foreach ($selection in $Node.Elements('selection')) {
        foreach ($explicit in $selection.Elements('explicit')) {
            $entities = Get-Attribute $explicit 'entities'
            if ($null -eq $entities) { $entities = 'all' }
            [ordered]@{ dim = Get-Attribute $explicit 'dim'; entities = $entities }
        }
    })
    if ($entries.Count -eq 0) { return $null }
    return $entries
}

function Get-Properties($Node) {
    $props = New-OrderedMap
    foreach ($property in $Node.Elements('propertyValue')) {
        $name = Get-Attribute $property 'name'
        if ($null -eq $name) { continue }
        $value = Get-Attribute $property 'value'
        if ($null -eq $value) { $value = Get-Attribute $property 'valueMatrix' }
        if ($null -eq $value) {
            $value = $property.ToString([System.Xml.Linq.SaveOptions]::DisableFormatting)
        }
        $props[$name] = $value
    }
    return $props
}

function Get-Feature($Node) {
    [ordered]@{
        op = Get-Attribute $Node 'op'
        name = Get-Attribute $Node 'name'
        disabled = ((Get-ChildValue $Node 'entityFlags') -match '\bDISABLED\b' -or
            (Get-ChildValue $Node 'active') -eq 'false')
    }
}

function Get-SequenceFeatures($Sequence, $Item) {
    foreach ($feature in $Sequence.Descendants($Item)) {
        $entry = Get-Feature $feature
        $entry.Insert(0, 'tag', (Get-Attribute $feature 'tag'))
        $entry.selection = Get-Selection $feature
        $entry.props = Get-Properties $feature
        $entry
    }
}

function Get-StudySummary($Node, $Props) {
    $summary = [ordered]@{}
    $key = Get-ChildValue $Node 'key'
    # COMSOL concatenates property names and values in this key.
    $patterns = [ordered]@{
        tunit = '(?:min|ms|us|\u00b5s|ns|ps|fs|as|ks|s|h|d)(?=tlist|usertol|rtol|$)'
        tlist = '.+?(?=usertol|rtol|time_discrete|geometricNonlinearity|activate|$)'
        activate = '.+?(?=useadvanceddisable|disabledvariables|disabledphysics|discretization|$)'
        usertol = 'on|off|true|false'
        rtol = '[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?'
    }
    foreach ($name in $patterns.Keys) {
        if ($Props.Contains("p:$name")) { $summary[$name] = $Props["p:$name"] }
        elseif ($Props.Contains($name)) { $summary[$name] = $Props[$name] }
        elseif ($key -cmatch ('(?<![A-Za-z])' + $name + '\s*[:=]\s*([^;\r\n]+)')) {
            $summary[$name] = $Matches[1].Trim()
        }
        elseif ($key -cmatch ('(?<!show)' + $name + '(' + $patterns[$name] + ')')) {
            $summary[$name] = $Matches[1]
        }
    }
    return $summary
}

function Read-MphSnapshot($Path) {
    $fullPath = Resolve-FullPath $Path
    for ($attempt = 0; ; $attempt++) {
        try {
            $before = Get-FileMeta $fullPath
            $stream = [System.IO.FileStream]::new($fullPath, 'Open', 'Read', 'ReadWrite')
            try {
                $zip = [System.IO.Compression.ZipArchive]::new($stream, 'Read', $true)
                try {
                    $entry = $zip.GetEntry('dmodel.xml')
                    if ($null -eq $entry) { throw "dmodel.xml is missing from '$fullPath'." }
                    $xmlStream = $entry.Open()
                    try {
                        $reader = [System.IO.StreamReader]::new($xmlStream)
                        try { $xml = [System.Xml.Linq.XDocument]::Load($reader) }
                        finally { $reader.Dispose() }
                    }
                    finally { $xmlStream.Dispose() }
                }
                finally { $zip.Dispose() }
            }
            finally { $stream.Dispose() }
            $meta = Get-FileMeta $fullPath
            if (-not (Test-SameFile $before $meta)) {
                throw [System.IO.IOException]::new("File changed while reading '$fullPath'.")
            }
            break
        }
        catch [System.IO.IOException] {
            if ($attempt -ge 10) { throw }
            Start-Sleep -Milliseconds 500
        }
    }

    $root = $xml.Root
    $meta.comsolVersion = Get-ChildValue $root 'comsolVersion'
    $snapshot = [ordered]@{ meta = $meta }
    foreach ($section in $sections) { $snapshot[$section] = New-OrderedMap }

    foreach ($modelParam in $root.Elements('ModelParam')) {
        $groups = New-OrderedMap
        foreach ($list in $modelParam.Elements('ModelParamGroupList')) {
            foreach ($group in $list.Descendants('ModelParamGroup')) {
                $groups[(Get-Attribute $group 'tag')] = Get-Attribute $group 'name'
            }
        }
        foreach ($expr in $modelParam.Descendants('expressions')) {
            $owner = $expr.Parent
            if ($owner.Name.LocalName -notin 'ModelParam', 'ModelParamGroup') { continue }
            $groupTag = Get-Attribute $expr 'groupTag'
            if (-not $groupTag) {
                $groupTag = 'default'
                if ($owner.Name.LocalName -eq 'ModelParamGroup') { $groupTag = Get-Attribute $owner 'tag' }
            }
            $snapshot.params[(Get-Attribute $expr 'name')] = [ordered]@{
                expr = Get-Attribute $expr 'expr'; groupTag = $groupTag; groupName = $groups[$groupTag]
            }
        }
    }

    foreach ($node in (Get-ListItems $root 'ExprList' 'Expr')) {
        $entry = Get-Feature $node
        $entry.Remove('op')
        $entry.selection = Get-Selection $node
        $entry.exprs = New-OrderedMap
        foreach ($expr in $node.Elements('expressions')) {
            $entry.exprs[(Get-Attribute $expr 'name')] = Get-Attribute $expr 'expr'
        }
        $snapshot.vars[(Get-Attribute $node 'tag')] = $entry
    }
    foreach ($node in (Get-ListItems $root 'FunctionFeatureList' 'FunctionFeature')) {
        $entry = Get-Feature $node
        $entry.props = Get-Properties $node
        $snapshot.functions[(Get-Attribute $node 'tag')] = $entry
    }
    foreach ($node in (Get-ListItems $root 'CplList' 'Cpl')) {
        $entry = Get-Feature $node
        $entry.selection = Get-Selection $node
        $entry.props = Get-Properties $node
        $snapshot.couplings[(Get-Attribute $node 'tag')] = $entry
    }
    foreach ($node in (Get-ListItems $root 'GeomList' 'GeomSequence')) {
        $snapshot.geometry[(Get-Attribute $node 'tag')] = [ordered]@{
            name = Get-Attribute $node 'name'
            lengthUnit = Get-ChildValue $node 'lengthUnit'
            features = @(Get-SequenceFeatures $node 'GeomFeature')
        }
    }
    foreach ($node in (Get-ListItems $root 'PhysicsList' 'Physics')) {
        $entry = Get-Feature $node
        $entry.identifier = Get-ChildValue $node 'identifier'
        $entry.selection = Get-Selection $node
        $entry.fieldComponents = @(
            foreach ($field in (Get-ListItems $node 'PhysicsFieldList' 'PhysicsField')) {
                $components = Get-ChildValue $field 'components'
                if ($null -ne $components) { $components }
            }
        )
        $entry.features = New-OrderedMap
        foreach ($feature in $node.Descendants('PhysicsFeature')) {
            $feat = Get-Feature $feature
            $feat.selection = Get-Selection $feature
            $feat.params = New-OrderedMap
            foreach ($param in $feature.Elements('param')) {
                $feat.params[(Get-Attribute $param 'param')] = Get-Attribute $param 'value'
            }
            $feat.props = Get-Properties $feature
            $tag = Get-Attribute $feature 'tag'
            # Nested physics tags are local to their parent feature.
            foreach ($parent in $feature.Ancestors('PhysicsFeature')) {
                $tag = (Get-Attribute $parent 'tag') + '/' + $tag
            }
            $entry.features[$tag] = $feat
        }
        $snapshot.physics[(Get-Attribute $node 'tag')] = $entry
    }
    foreach ($node in (Get-ListItems $root 'MeshList' 'MeshSequence')) {
        $snapshot.mesh[(Get-Attribute $node 'tag')] = [ordered]@{
            features = @(Get-SequenceFeatures $node 'MeshFeature')
        }
    }
    foreach ($node in (Get-ListItems $root 'StudyList' 'Study')) {
        $steps = @(foreach ($step in $node.Descendants('StudyFeature')) {
            $entry = Get-Feature $step
            $entry.Insert(0, 'tag', (Get-Attribute $step 'tag'))
            $entry.props = Get-Properties $step
            $entry.keySummary = Get-StudySummary $step $entry.props
            $entry
        })
        $snapshot.studies[(Get-Attribute $node 'tag')] = [ordered]@{
            name = Get-Attribute $node 'name'; steps = $steps
        }
    }
    $snapshot.results = @(foreach ($results in $root.Elements('Results')) {
        foreach ($group in $results.Descendants()) {
            if ($group.Name.LocalName -ne 'PlotGroup' -and
                ($group.Name.LocalName -ne 'ResultFeature' -or (Get-Attribute $group 'op') -notlike 'PlotGroup*')) { continue }
            [ordered]@{
                tag = Get-Attribute $group 'tag'
                op = Get-Attribute $group 'op'
                name = Get-Attribute $group 'name'
                plots = @(foreach ($plot in $group.Descendants()) {
                    if ($plot.Name.LocalName -ne 'Plot' -and
                        ($plot.Name.LocalName -ne 'ResultFeature' -or (Get-Attribute $plot 'op') -like 'PlotGroup*')) { continue }
                    [ordered]@{
                        tag = Get-Attribute $plot 'tag'; op = Get-Attribute $plot 'op'
                        name = Get-Attribute $plot 'name'; props = Get-Properties $plot
                    }
                })
            }
        }
    })
    return $snapshot
}

function Read-Cache($Path) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return }
    $json = Get-Content -LiteralPath $Path -Encoding UTF8 -Raw
    try { $jsonReader.DeserializeObject($json) }
    catch [System.ArgumentException] { return }
    catch [System.InvalidOperationException] { return }
}

function Write-Cache($Path, $Snapshot) {
    $directory = [System.IO.Path]::GetDirectoryName($Path)
    [void][System.IO.Directory]::CreateDirectory($directory)
    $temp = [System.IO.Path]::Combine($directory, [System.IO.Path]::GetRandomFileName())
    try {
        $Snapshot | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $temp -Encoding UTF8
        if (Test-Path -LiteralPath $Path -PathType Leaf) {
            [System.IO.File]::Replace($temp, $Path, [NullString]::Value)
        }
        else {
            [System.IO.File]::Move($temp, $Path)
        }
    }
    finally {
        if (Test-Path -LiteralPath $temp) { Remove-Item -LiteralPath $temp }
    }
}

function Get-Reference {
    $cached = Read-Cache $refCachePath
    if ($null -ne $cached -and (Test-SameFile $cached.meta (Get-FileMeta $refPath))) { return $cached }
    $snapshot = Read-MphSnapshot $refPath
    Write-Cache $refCachePath $snapshot
    return $snapshot
}

function Get-TaggedItems($Items) {
    $byTag = New-OrderedMap
    foreach ($item in $Items) {
        if ($item -isnot [System.Collections.IDictionary] -or -not $item.tag -or
            $byTag.Contains($item.tag)) { return }
        $byTag[$item.tag] = $item
    }
    return $byTag
}

function Get-Changes($Old, $New, [string]$Path) {
    if ($Old -is [System.Collections.IDictionary] -and $New -is [System.Collections.IDictionary]) {
        $newKeys = [System.Collections.Generic.HashSet[string]]::new([System.StringComparer]::Ordinal)
        foreach ($entry in $New.GetEnumerator()) { [void]$newKeys.Add($entry.Key) }
        $oldKeys = [System.Collections.Generic.HashSet[string]]::new([System.StringComparer]::Ordinal)
        foreach ($entry in $Old.GetEnumerator()) {
            $name = $entry.Key
            [void]$oldKeys.Add($name)
            $childPath = $Path + '/' + $name.Replace('~', '~0').Replace('/', '~1')
            if ($newKeys.Contains($name)) { Get-Changes $entry.Value $New[$name] $childPath }
            else { [ordered]@{ kind = 'removed'; path = $childPath; old = $entry.Value } }
        }
        foreach ($entry in $New.GetEnumerator()) {
            if ($oldKeys.Contains($entry.Key)) { continue }
            $childPath = $Path + '/' + $entry.Key.Replace('~', '~0').Replace('/', '~1')
            [ordered]@{ kind = 'added'; path = $childPath; new = $entry.Value }
        }
        return
    }
    if ($Old -is [array] -and $New -is [array]) {
        $oldTags = Get-TaggedItems $Old
        $newTags = Get-TaggedItems $New
        if ($null -ne $oldTags -and $null -ne $newTags) {
            Get-Changes $oldTags $newTags $Path
            $oldOrder = @($oldTags.Keys | Where-Object { $newTags.Contains($_) })
            $newOrder = @($newTags.Keys | Where-Object { $oldTags.Contains($_) })
            if (($oldOrder -join [char]0) -cne ($newOrder -join [char]0)) {
                [ordered]@{ kind = 'modified'; path = ($Path + '/$order'); old = $oldOrder; new = $newOrder }
            }
            return
        }
        for ($i = 0; $i -lt [Math]::Max($Old.Length, $New.Length); $i++) {
            if ($i -ge $Old.Length) { [ordered]@{ kind = 'added'; path = "$Path/$i"; new = $New[$i] } }
            elseif ($i -ge $New.Length) { [ordered]@{ kind = 'removed'; path = "$Path/$i"; old = $Old[$i] } }
            else { Get-Changes $Old[$i] $New[$i] "$Path/$i" }
        }
        return
    }
    if (-not [object]::Equals($Old, $New)) {
        [ordered]@{ kind = 'modified'; path = $Path; old = $Old; new = $New }
    }
}

function Get-SectionTags($Section) {
    if ($Section -is [System.Collections.IDictionary]) {
        foreach ($entry in $Section.GetEnumerator()) { $entry.Key }
    }
    else { foreach ($entry in $Section) { $entry.tag } }
}

function Show-Coverage($Target, $Reference, [bool]$Compare) {
    'Target saved {0} ({1} bytes)' -f $Target.meta.lastWriteTimeUtc, $Target.meta.length
    'Reference saved {0} ({1} bytes)' -f $Reference.meta.lastWriteTimeUtc, $Reference.meta.length
    if ($Compare) { '{0,-12} {1,8} {2,10} {3,8}' -f 'Section', 'Target', 'Reference', 'Shared' }
    else { '{0,-12} {1,8} {2,10}' -f 'Section', 'Target', 'Reference' }
    foreach ($section in $sections) {
        $targetTags = @(Get-SectionTags $Target[$section])
        $refTags = @(Get-SectionTags $Reference[$section])
        if ($Compare) {
            $shared = @($targetTags | Where-Object { $_ -cin $refTags }).Count
            '{0,-12} {1,8} {2,10} {3,8}' -f $section, $targetTags.Count, $refTags.Count, $shared
        }
        else { '{0,-12} {1,8} {2,10}' -f $section, $targetTags.Count, $refTags.Count }
    }
}

$targetPath = Resolve-FullPath $targetPath
$refPath = Resolve-FullPath $refPath
$statePath = Resolve-FullPath $statePath
$refCachePath = Resolve-FullPath $refCachePath
$reference = Get-Reference

if ($Mode -eq 'Snapshot') {
    $target = Read-MphSnapshot $targetPath
    Write-Cache $statePath $target
    Show-Coverage $target $reference $false
    exit 0
}

$target = Read-Cache $statePath
if ($Mode -eq 'Compare') {
    if ($null -eq $target -or -not (Test-SameFile $target.meta (Get-FileMeta $targetPath))) {
        $target = Read-MphSnapshot $targetPath
    }
    Show-Coverage $target $reference $true
    exit 0
}
if ($null -eq $target -or $target.meta.file -ine $targetPath) {
    $target = Read-MphSnapshot $targetPath
    Write-Cache $statePath $target
}

$candidate = $null
$quiet = [System.Diagnostics.Stopwatch]::new()
while ($true) {
    $current = Get-FileMeta $targetPath
    if ($null -eq $current -or (Test-SameFile $target.meta $current)) {
        $candidate = $null
        $quiet.Reset()
    }
    else {
        if (-not (Test-SameFile $candidate $current)) {
            $candidate = $current
            $quiet.Restart()
        }
        if ($quiet.ElapsedMilliseconds -ge $debounceMs) {
            $updated = Read-MphSnapshot $targetPath
            if (Test-SameFile $candidate $updated.meta) { break }
            $candidate = $null
            $quiet.Reset()
        }
    }
    $delay = $pollMs
    if ($null -ne $candidate) {
        $delay = [Math]::Min($pollMs, [Math]::Max(1, $debounceMs - $quiet.ElapsedMilliseconds))
    }
    Start-Sleep -Milliseconds $delay
}

$reference = Get-Reference
$changes = [ordered]@{}
$refSections = [ordered]@{}
foreach ($section in $sections) {
    $items = @(Get-Changes $target[$section] $updated[$section] '')
    if ($items.Count -eq 0) { continue }
    $changes[$section] = $items
    $refSections[$section] = $reference[$section]
}
if ($target.meta.comsolVersion -cne $updated.meta.comsolVersion) {
    $changes.meta = @(Get-Changes $target.meta.comsolVersion $updated.meta.comsolVersion '/comsolVersion')
    $refSections.meta = $reference.meta
}
$status = 'SEMANTIC_XML_CHANGE'
if ($changes.Count -eq 0) { $status = 'NO_SEMANTIC_XML_CHANGE' }
$report = [ordered]@{
    status = $status
    save = [ordered]@{
        oldLastWriteTimeUtc = $target.meta.lastWriteTimeUtc
        lastWriteTimeUtc = $updated.meta.lastWriteTimeUtc
        oldLength = $target.meta.length
        length = $updated.meta.length
    }
    changes = $changes
    reference = $refSections
}
$output = $report | ConvertTo-Json -Depth 12 -Compress
Write-Cache $statePath $updated
$output
exit 0
