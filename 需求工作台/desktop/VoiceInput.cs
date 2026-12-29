using System;
using System.Globalization;
using System.Collections.Generic;
using System.Linq;
using System.Speech.Recognition;

// One utterance per explicit click. The browser inserts text into its regular editor.
// Audio stays in the Windows recognizer. No project is changed by this class.
public sealed class VoiceInput : IDisposable
{
    readonly Action<string> output;
    SpeechRecognitionEngine engine;
    string handle;
    int serial;
    public VoiceInput(Action<string> send){ output=send; }

    public static SpeechRecognitionEngine Create(string[] labels)
    {
        RecognizerInfo info=SpeechRecognitionEngine.InstalledRecognizers()
            .FirstOrDefault(x=>x.Culture.Name.Equals("zh-CN",StringComparison.OrdinalIgnoreCase));
        if(info==null)throw new InvalidOperationException("未安装中文语音识别。");
        var rec=new SpeechRecognitionEngine(info);
        try {
            rec.InitialSilenceTimeout=TimeSpan.FromSeconds(9);
            rec.BabbleTimeout=TimeSpan.FromSeconds(8);
            rec.EndSilenceTimeout=TimeSpan.FromMilliseconds(850);
            rec.EndSilenceTimeoutAmbiguous=TimeSpan.FromMilliseconds(1250);
            var terms=new HashSet<string>(new[]{"宽度","高度","长度","孔距","孔径","直径","厚度","半径","深度","间距","角度","这个","这里","它","这边","这个孔"});
            foreach(string word in labels.Take(48)){
                var s=word.Trim();
                if(s.Length>0&&s.Length<=24&&!s.Any(char.IsControl))terms.Add(s);
            }
            var free=new DictationGrammar();
            rec.LoadGrammar(free);
            try{
                free.SetDictationContext(String.Join("，",terms),"毫米");
                var g=new GrammarBuilder{Culture=info.Culture};
                g.Append(new Choices("请","请帮我","帮我","麻烦","再","给我"),0,1);
                g.Append(new Choices("把","将"),0,1);
                g.Append(new Choices(terms.ToArray()));
                g.Append(new Choices("改成","换成","调到","改为","改到","设成","缩到","放大到","减到","缩小到","调成","加","减","增加","减少","变成","设为","调整到","调整为","加宽","缩窄","再加","再减"));
                var numbers=Enumerable.Range(0,1000).Select(x=>x.ToString(CultureInfo.InvariantCulture)).ToArray();
                g.Append(new Choices(numbers));
                var fraction=new GrammarBuilder{Culture=info.Culture};
                fraction.Append("点");fraction.Append(new Choices(numbers.Take(10).ToArray()),1,2);
                g.Append(fraction,0,1);
                g.Append(new Choices("毫米","厘米","度","个","公分"),0,1);
                rec.LoadGrammar(new Grammar(g){Name="parameter",Priority=1});
                var edit=new GrammarBuilder{Culture=info.Culture};
                edit.Append(new Choices("帮我","请","我想","能不能","可不可以"),0,1);
                edit.Append(new Choices("把","让","将"),0,1);
                edit.Append(new Choices("中间","左边","右边","上面","下面","底下","底部","前面","后面","背面","周围"),0,1);
                edit.Append(new Choices("这个","那个","这条","那条","这几个","这个地方","这两个","这些","这块","这边的","的"),0,1);
                edit.Append(new Choices(terms.Concat(new[]{"孔","面","边","脚","槽","开口","圆角","凸台","台阶","间隙","边缘","底座","底板","顶面","外形","支架","支撑","加强筋","整体","厚薄","尺寸","弧度"}).ToArray()));
                edit.Append(new Choices("再","能不能","能再","稍微","稍微再","变得","可以再"),0,1);
                edit.Append(new Choices("宽","窄","高","低","短","长","大","小","薄","厚","圆润","靠近","往左移","往右移","向上移","向下移","加宽","加厚","放大","缩小","往里收","往外移"));
                edit.Append(new Choices("一点","一些","点","一点点","一点吧","一点儿","些","点吧","一点吗"));
                rec.LoadGrammar(new Grammar(edit){Name="relative",Priority=1});
                var discuss=new GrammarBuilder{Culture=info.Culture};
                discuss.Append(new Choices("再","可以","能不能","请","请你"),0,1);
                discuss.Append(new Choices("帮我","给我","和我一起"),0,1);
                discuss.Append(new Choices("看","看看","试","想","比较","推荐","设计","换","做","给","提","换成"));
                discuss.Append(new Choices("一下","一个","另一个","几个","两个","几种","两种","下一步","另外一种","别的","不同的","一份"));
                discuss.Append(new Choices("方向","建议","方案","造型","样子","思路","形状","做法","改法","版本"));
                rec.LoadGrammar(new Grammar(discuss){Name="idea",Priority=1});
            }catch(ArgumentException){}catch(InvalidOperationException){}catch(NotSupportedException){}
            return rec;
        } catch {rec.Dispose();throw;}
    }
    public void Command(string message)
    {
        if(message==null||!message.StartsWith("voice|",StringComparison.Ordinal)||message.Length>3200)return;
        string[] fields=message.Split('|');
        if(fields.Length<3||fields[2].Length<1||fields[2].Length>64||!fields[2].All(x=>char.IsLetterOrDigit(x)||x=='-'))return;
        if(fields[1]=="cancel"){if(fields[2]==handle)Dispose();return;}
        if(fields[1]=="finish"){
            if(fields[2]==handle&&engine!=null){
                try{engine.RecognizeAsyncStop();}catch(InvalidOperationException){Dispose();}
            }
            return;
        }
        if(fields[1]!="start")return;
        Dispose();handle=fields[2];
        int key=serial;
        string id=handle;
        try{
            var rec=engine=Create(fields.Skip(3).ToArray());
            rec.SpeechHypothesized+=(s,e)=>{if(key==serial)output("voice|"+id+"|partial|"+e.Result.Text);};
            rec.RecognizeCompleted+=(s,e)=>{
                if(key!=serial)return;
                string msg=e.Error!=null?"error|听写中断了，请检查麦克风。":e.Cancelled||e.Result==null||String.IsNullOrWhiteSpace(e.Result.Text)
                    ?"empty|没听清，再说一次或直接打字。":"text|"+e.Result.Text;
                output("voice|"+id+"|"+msg);
                if(key==serial)Dispose();
            };
            rec.SetInputToDefaultAudioDevice();
            rec.RecognizeAsync(RecognizeMode.Single);
            output("voice|"+id+"|ready|");
        }catch(Exception){
            output("voice|"+id+"|error|中文听写暂不可用。请检查麦克风和语音语言，也可在输入框按 Win + H。");
            Dispose();
        }
    }
    public void Dispose(){
        ++serial;
        var previous=engine;engine=null;handle=null;
        if(previous==null)return;
        try{previous.RecognizeAsyncCancel();}catch(InvalidOperationException){}
        previous.Dispose();
    }
}
