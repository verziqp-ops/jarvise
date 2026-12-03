using System.Globalization;
using System.Net.Http;
using System.Text;
using System.Text.RegularExpressions;
using System.Xml.Linq;

namespace Jarvis.Desktop;

static class NeuralSpeech {
    public static (string Locale,string Name) VoiceFor(Settings settings) => (settings.ReplyLanguage,settings.Voice=="jarvis") switch {
        ("en",true)=>("en-GB","en-GB-RyanNeural"),
        ("en",false)=>("en-US",settings.Voice=="mita"?"en-US-AriaNeural":"en-US-JennyNeural"),
        ("ru",true)=>("ru-RU","ru-RU-DmitryNeural"),
        ("ru",false)=>("ru-RU","ru-RU-SvetlanaNeural"),
        (_,true)=>("uk-UA","uk-UA-OstapNeural"),
        _=>("uk-UA","uk-UA-PolinaNeural")
    };
    public static async Task Generate(string text,Settings settings,string key,string output,CancellationToken ct) {
        var region=settings.SpeechRegion.Trim().ToLowerInvariant();
        if(!Regex.IsMatch(region,@"\A[a-z0-9]{2,40}\z")||string.IsNullOrWhiteSpace(key))
            throw new InvalidOperationException("Вкажи регіон і ключ ресурсу Azure Speech у «Голос і стиль».");
        var (locale,name)=VoiceFor(settings);
        XNamespace ns="http://www.w3.org/2001/10/synthesis";
        var rate=(settings.Rate*4+(settings.Voice=="mita"?6:0)).ToString(CultureInfo.InvariantCulture)+"%";
        var pitch=(settings.VoicePitch+(settings.Voice=="anime"?1.5:settings.Voice=="jarvis"?-1:0)).ToString(CultureInfo.InvariantCulture)+"st";
        var ssml=new XElement(ns+"speak",new XAttribute("version","1.0"),new XAttribute(XNamespace.Xml+"lang",locale),
            new XElement(ns+"voice",new XAttribute("name",name),new XElement(ns+"prosody",new XAttribute("rate",rate),new XAttribute("pitch",pitch),text)));
        using var client=new HttpClient(new HttpClientHandler{AllowAutoRedirect=false}){Timeout=TimeSpan.FromSeconds(35)};
        using var request=new HttpRequestMessage(HttpMethod.Post,$"https://{region}.tts.speech.microsoft.com/cognitiveservices/v1");
        request.Headers.Add("Ocp-Apim-Subscription-Key",key);
        request.Headers.Add("X-Microsoft-OutputFormat","riff-24khz-16bit-mono-pcm");
        request.Headers.UserAgent.ParseAdd("Jarvis-Assistant/2.1.3");
        request.Content=new StringContent(ssml.ToString(SaveOptions.DisableFormatting),Encoding.UTF8,"application/ssml+xml");
        using var response=await client.SendAsync(request,ct);
        if(!response.IsSuccessStatusCode)throw new InvalidOperationException($"Azure Speech: HTTP {(int)response.StatusCode}. Перевір ключ, регіон і ліміт.");
        await File.WriteAllBytesAsync(output,await response.Content.ReadAsByteArrayAsync(ct),ct);
    }
}
