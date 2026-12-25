using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Text;
using UnityEngine;

namespace TrafficTwin.Client
{
    // World files. On the desktop they are read from StreamingAssets. In the browser scripts/bake_web_city.py has cut them
    // into a base pack and 960 m blocks, and each file is a sparse stream over the blocks received so far.
    public static class Vault
    {
        sealed class Sparse
        {
            public long length;
            public readonly List<(long offset,byte[] data)> fixedParts=new();
            public long[] starts=Array.Empty<long>();
            public int[] sizes, blocks;
        }

        sealed class View : Stream
        {
            public readonly Sparse file;
            long start=-1;
            byte[] part;
            public View(Sparse file) => this.file=file;
            public override bool CanRead => true;
            public override bool CanSeek => true;
            public override bool CanWrite => false;
            public override long Length => file.length;
            public override long Position { get; set; }
            public override void Flush() { }
            public override void SetLength(long value) => throw new NotSupportedException();
            public override void Write(byte[] buffer,int offset,int count) => throw new NotSupportedException();
            public override long Seek(long offset,SeekOrigin origin) =>
                Position=origin==SeekOrigin.Begin ? offset : origin==SeekOrigin.Current ? Position+offset : Length+offset;

            public override int Read(byte[] buffer,int offset,int count)
            {
                if(Position>=file.length) return 0;
                if(part==null || Position<start || Position>=start+part.Length)
                {
                    if(!Locate(file,Position,out start,out part)) throw new IOException("World data has not arrived");
                }
                int from=(int)(Position-start), n=Math.Min(count,part.Length-from);
                Buffer.BlockCopy(part,from,buffer,offset,n);
                Position+=n;
                return n;
            }
        }

        static Dictionary<string,Sparse> files;
        static readonly Dictionary<int,Dictionary<(Sparse,long),byte[]>> held=new();
        static readonly Dictionary<int,float> used=new();
        static readonly List<string> order=new();
        static readonly Dictionary<int,(long bytes,List<(int file,long offset,int size,int stride)> parts)> catalogue=new();
        public static readonly List<int> Wanted=new();
        static readonly HashSet<int> waiting=new();
        public static bool Packed => files!=null;
        public static int Blocks => held.Count;
        const int MostHeld=70;

        static string Disk(string name) => Path.Combine(Application.streamingAssetsPath,name);
        public static bool Exists(string name) => Packed ? files.ContainsKey(name) : File.Exists(Disk(name));
        public static Stream Open(string name)
        {
            if(!Packed) return File.OpenRead(Disk(name));
            if(!files.TryGetValue(name,out var file)) throw new FileNotFoundException(name);
            return new View(file);
        }
        public static byte[] Bytes(string name)
        {
            if(!Packed) return File.ReadAllBytes(Disk(name));
            using var stream=Open(name);
            var data=new byte[stream.Length];
            for(int n=0;n<data.Length;) n+=stream.Read(data,n,data.Length-n);
            return data;
        }
        public static string Text(string name) => Encoding.UTF8.GetString(Bytes(name));

        static bool Locate(Sparse file,long position,out long start,out byte[] data)
        {
            int low=0, high=file.fixedParts.Count-1;
            while(low<=high)
            {
                int mid=(low+high)/2;
                var p=file.fixedParts[mid];
                if(position<p.offset) high=mid-1;
                else if(position>=p.offset+p.data.Length) low=mid+1;
                else { start=p.offset; data=p.data; return true; }
            }
            int at=Part(file,position);
            if(at>=0 && held.TryGetValue(file.blocks[at],out var block) && block.TryGetValue((file,file.starts[at]),out data))
            {
                start=file.starts[at];
                return true;
            }
            start=0;
            data=null;
            return false;
        }

        static int Part(Sparse file,long position)
        {
            int at=Array.BinarySearch(file.starts,position);
            if(at<0) at=~at-1;
            return at>=0 && position<file.starts[at]+file.sizes[at] ? at : -1;
        }

        // True when a cell can be read now. In the browser a missing block is asked for, once.
        public static bool Ready(BinaryReader reader,long offset)
        {
            if(!(reader.BaseStream is View view)) return true;
            var file=view.file;
            int at=Part(file,offset);
            if(at<0) return false;  // outside the published area
            int id=file.blocks[at];
            if(held.ContainsKey(id)) { used[id]=Time.unscaledTime; return true; }
            if(waiting.Add(id)) Wanted.Add(id);
            return false;
        }

        static byte[] Inflate(byte[] packed)
        {
            using var input=new GZipStream(new MemoryStream(packed),CompressionMode.Decompress);
            using var output=new MemoryStream(packed.Length*3);
            input.CopyTo(output);
            return output.ToArray();
        }

        // Bytes stored by position within a record compress better. Put them back in order.
        static byte[] Order(byte[] data,int from,int size,int stride)
        {
            var result=new byte[size];
            if(stride<2) { Buffer.BlockCopy(data,from,result,0,size); return result; }
            int rows=size/stride, k=from;
            for(int column=0;column<stride;column++)
                for(int row=0,at=column;row<rows;row++,at+=stride) result[at]=data[k++];
            for(int at=rows*stride;at<size;at++) result[at]=data[k++];
            return result;
        }

        public static void ReadBase(byte[] packed)
        {
            using var reader=new BinaryReader(new MemoryStream(Inflate(packed)));
            if(new string(reader.ReadChars(4))!="KTC1") throw new InvalidDataException("City pack");
            var next=new Dictionary<string,Sparse>();
            order.Clear();
            catalogue.Clear();
            held.Clear();
            int count=reader.ReadInt32();
            for(int i=0;i<count;i++)
            {
                string name=reader.ReadString();
                order.Add(name);
                next.Add(name,new Sparse { length=reader.ReadInt64() });
            }
            int parts=reader.ReadInt32();
            var table=new (int file,long offset,int size,int stride)[parts];
            for(int i=0;i<parts;i++) table[i]=(reader.ReadInt32(),reader.ReadInt64(),reader.ReadInt32(),reader.ReadInt32());
            int blocks=reader.ReadInt32();
            var places=new Dictionary<Sparse,List<(long offset,int size,int block)>>();
            foreach(var f in next.Values) places[f]=new();
            for(int i=0;i<blocks;i++)
            {
                int id=reader.ReadInt32(), n=reader.ReadInt32();
                long bytes=reader.ReadInt64();
                var list=new List<(int,long,int,int)>(n);
                for(int k=0;k<n;k++)
                {
                    var part=(file:reader.ReadInt32(),offset:reader.ReadInt64(),size:reader.ReadInt32(),stride:reader.ReadInt32());
                    list.Add(part);
                    places[next[order[part.file]]].Add((part.offset,part.size,id));
                }
                catalogue.Add(id,(bytes,list));
            }
            foreach(var part in table)
            {
                var data=reader.ReadBytes(part.size);
                if(data.Length!=part.size) throw new InvalidDataException("City pack length");
                next[order[part.file]].fixedParts.Add((part.offset,Order(data,0,part.size,part.stride)));
            }
            foreach(var pair in places)
            {
                pair.Key.fixedParts.Sort((a,b)=>a.offset.CompareTo(b.offset));
                pair.Value.Sort((a,b)=>a.offset.CompareTo(b.offset));
                pair.Key.starts=pair.Value.ConvertAll(p=>p.offset).ToArray();
                pair.Key.sizes=pair.Value.ConvertAll(p=>p.size).ToArray();
                pair.Key.blocks=pair.Value.ConvertAll(p=>p.block).ToArray();
            }
            files=next;
        }

        public static void ReadBlock(int id,byte[] packed)
        {
            waiting.Remove(id);
            var data=Inflate(packed);
            var entry=catalogue[id];
            if(data.Length!=entry.bytes) throw new InvalidDataException("City block length");
            var parts=new Dictionary<(Sparse,long),byte[]>();
            int at=0;
            foreach(var part in entry.parts)
            {
                parts.Add((files[order[part.file]],part.offset),Order(data,at,part.size,part.stride));
                at+=part.size;
            }
            held[id]=parts;
            used[id]=Time.unscaledTime;
            while(held.Count>MostHeld)
            {
                int oldest=-1;
                foreach(var pair in used) if(oldest<0 || pair.Value<used[oldest]) oldest=pair.Key;
                held.Remove(oldest);
                used.Remove(oldest);
            }
        }

        // A failed download may be asked for again.
        public static void Forget(int id) => waiting.Remove(id);
    }
}
