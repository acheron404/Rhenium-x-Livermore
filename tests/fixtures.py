"""Tiny original triangle fixtures for validating all static import paths."""
import struct,json,base64
def make(dst):
    (dst/'test.fbx').write_text("""; FBX 7.4.0 project file
FBXHeaderExtension:  {
	FBXHeaderVersion: 1003
	FBXVersion: 7400
}
Objects:  {
	Geometry: 100, "Geometry::Piece", "Mesh" {
		Vertices: *9 {
			a: 0,0,0,1,0,0,0,1,0
		}
		PolygonVertexIndex: *3 {
			a: 0,1,-3
		}
	}
	Model: 101, "Model::Piece", "Mesh" {
		Version: 232
	}
}
Connections:  {
	C: "OO",100,101
	C: "OO",101,0
}
""")
    (dst/'test.dae').write_text('''<COLLADA xmlns="http://www.collada.org/2005/11/COLLADASchema" version="1.4.1">
<asset><unit meter="1"/><up_axis>Z_UP</up_axis></asset>
<library_geometries><geometry id="piece"><mesh>
<source id="pos"><float_array id="p" count="9">0 0 0 1 0 0 0 1 0</float_array><technique_common>
<accessor source="#p" count="3" stride="3"><param name="X" type="float"/><param name="Y" type="float"/><param name="Z" type="float"/></accessor></technique_common></source>
<vertices id="vert"><input semantic="POSITION" source="#pos"/></vertices>
<triangles count="1"><input offset="0" semantic="VERTEX" source="#vert"/><p>0 1 2</p></triangles></mesh></geometry></library_geometries>
<library_visual_scenes><visual_scene id="stage"><node id="part"><instance_geometry url="#piece"/></node></visual_scene></library_visual_scenes>
<scene><instance_visual_scene url="#stage"/></scene></COLLADA>''')
    raw=struct.pack('<9f',0,0,0,1,0,0,0,1,0)
    d=dict(asset={'version':'2.0'},buffers=[dict(byteLength=36)],
        bufferViews=[dict(buffer=0,byteLength=36)],accessors=[dict(bufferView=0,componentType=5126,count=3,type='VEC3',min=[0,0,0],max=[1,1,0])],
        meshes=[dict(primitives=[dict(attributes={'POSITION':0})])],nodes=[dict(mesh=0)],scenes=[dict(nodes=[0])],scene=0)
    js=json.dumps(d).encode();js+=b' '*(-len(js)%4)
    (dst/'test.glb').write_bytes(struct.pack('<4sIIII',b'glTF',2,len(js)+64,len(js),0x4E4F534A)+js+struct.pack('<II',36,0x004E4942)+raw)
    d['buffers'][0]['uri']='tri.bin'
    (dst/'test.gltf').write_text(json.dumps(d));(dst/'tri.bin').write_bytes(raw)
    return [['test.fbx'],['test.dae'],['test.glb'],['test.gltf','tri.bin']]
