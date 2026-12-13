# Local SAPI only. Capture speech-engine start times rather than estimate by word count.
param([Parameter(Mandatory=$true)][string]$Directory)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Speech
Add-Type -ReferencedAssemblies System.Speech,System.Collections -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Speech.Synthesis;
public class V11Speech {
    public static string[] Speak(string path, string line) {
        var rows = new List<string>();
        using (var s = new SpeechSynthesizer()) {
            s.SelectVoice("Microsoft Ravi");
            s.Rate = 0;
            s.SpeakProgress += (sender, a) => rows.Add(a.AudioPosition.TotalMilliseconds.ToString("0") + "|" + a.Text);
            s.SetOutputToWaveFile(path);
            s.Speak(line);
        }
        return rows.ToArray();
    }
}
'@
$lines = @(
"Can a paper plane beat a racing drone across this studio?",
"We we built two paper planes and picked the faster one.",
"First we test the",
"First we test the wings and measure the balance.",
"First we test the wings and measure the balance.",
"Mic check one two.",
"Now the drone gets a five second head start.",
"The pilot thinks this will be easy.",
"Wait for it.",
"The drone forgot to charge.",
"Really really close, right?",
"The plane glides past the finish line with room to spare.",
"The winning score is seventy two percent.",
"The whole build cost just four hundred and ninety nine rupees.",
"Next time we race outside, and bring a spare battery."
)
for ($i=0; $i -lt $lines.Count; $i++) {
    $p=Join-Path $Directory "line$i"
    [V11Speech]::Speak("$p.wav",$lines[$i]) | Set-Content "$p.txt" -Encoding UTF8
}
