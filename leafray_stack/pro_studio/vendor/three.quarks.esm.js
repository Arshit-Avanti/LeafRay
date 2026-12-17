import{Triangle as gi}from "/vendor/three.module.js";import{Vector3 as mr}from "/vendor/three.module.js";var Ft=class o{constructor(e){this.type="mesh_surface";this._triangleIndexToArea=[];this._tempA=new mr;this._tempB=new mr;this._tempC=new mr;e&&(this.geometry=e)}get geometry(){return this._geometry}set geometry(e){if(this._geometry=e,e===void 0||typeof e=="string")return;let t=new gi;this._triangleIndexToArea.length=0;let r=0;if(!e.getIndex())return;let i=e.getIndex().array,s=i.length/3;this._triangleIndexToArea.push(0);for(let n=0;n<s;n++)t.setFromAttributeAndIndices(e.getAttribute("position"),i[n*3],i[n*3+1],i[n*3+2]),r+=t.getArea(),this._triangleIndexToArea.push(r);e.userData.triangleIndexToArea=this._triangleIndexToArea}initialize(e){let t=this._geometry;if(!t||t.getIndex()===null){e.position.set(0,0,0),e.velocity.set(0,0,1).multiplyScalar(e.startSpeed);return}let r=this._triangleIndexToArea.length-1,i=0,s=r,n=Math.random()*this._triangleIndexToArea[r];for(;i+1<s;){let c=Math.floor((i+s)/2);n<this._triangleIndexToArea[c]?s=c:i=c}let l=Math.random(),a=Math.random();l+a>1&&(l=1-l,a=1-a);let m=t.getIndex().array[i*3],h=t.getIndex().array[i*3+1],u=t.getIndex().array[i*3+2],f=t.getAttribute("position");this._tempA.fromBufferAttribute(f,m),this._tempB.fromBufferAttribute(f,h),this._tempC.fromBufferAttribute(f,u),this._tempB.sub(this._tempA),this._tempC.sub(this._tempA),this._tempA.addScaledVector(this._tempB,l).addScaledVector(this._tempC,a),e.position.copy(this._tempA),this._tempA.copy(this._tempB).cross(this._tempC).normalize(),e.velocity.copy(this._tempA).normalize().multiplyScalar(e.startSpeed)}toJSON(){return{type:"mesh_surface",mesh:this._geometry?this._geometry.uuid:""}}static fromJSON(e,t){return new o(t.geometries[e.geometry])}clone(){return new o(this._geometry)}update(e,t){}},_r={id:"three.quarks",initialize:()=>{},emitterShapes:[{type:"mesh_surface",params:[["geometry",["geometry"]]],constructor:Ft,loadJSON:Ft.fromJSON}],behaviors:[]};import*as Gr from "/vendor/three.module.js";var Or=`
#ifdef SOFT_PARTICLES

    /* #ifdef LOGDEPTH
    float distSample = linearize_depth_log(sampleDepth, near, far);
    #else
    float distSample = ortho ? linearize_depth_ortho(sampleDepth, near, far) : linearize_depth(sampleDepth, near, far);
    #endif */

    vec2 p2 = projPosition.xy / projPosition.w;
    
    p2 = 0.5 * p2 + 0.5;

    float readDepth = texture2D(depthTexture, p2.xy).r;
    float viewDepth = linearize_depth(readDepth);

    float softParticlesFade = saturate(SOFT_INV_FADE_DISTANCE * ((viewDepth - SOFT_NEAR_FADE) - linearDepth));
    
    gl_FragColor *= softParticlesFade;

    //gl_FragColor = vec4(softParticlesFade , 0, 0, 1);
#endif
`;var zr=`
#ifdef SOFT_PARTICLES

    uniform sampler2D depthTexture;
    uniform vec4 projParams;
    uniform vec2 softParams;

    varying vec4 projPosition;
    varying float linearDepth;

    #define SOFT_NEAR_FADE softParams.x
    #define SOFT_INV_FADE_DISTANCE softParams.y

    #define zNear projParams.x
    #define zFar projParams.y

    float linearize_depth(float d)
    {
        return (zFar * zNear) / (zFar - d * (zFar - zNear));
    }

#endif
`;var Pr=`
#ifdef SOFT_PARTICLES
    varying vec4 projPosition;
    varying float linearDepth;
#endif
`;var Tr=`
#ifdef SOFT_PARTICLES
    projPosition = gl_Position;
    linearDepth = -mvPosition.z;
#endif
`;var Er=`
#ifdef USE_MAP
    vec4 texelColor = texture2D( map, vUv);
    #ifdef TILE_BLEND
        texelColor = mix( texelColor, texture2D( map, vUvNext ), vUvBlend );
    #endif
    diffuseColor *= texelColor;
#endif
`;var Nr=`
#if defined( USE_UV ) || defined( USE_ANISOTROPY )

	varying vec2 vUv;
#ifdef TILE_BLEND
    varying vec2 vUvNext;
    varying float vUvBlend;
#endif

#endif
#ifdef USE_MAP

	uniform mat3 mapTransform;
	varying vec2 vMapUv;
#ifdef TILE_BLEND
    varying vec2 vMapUvNext;
#endif

#endif
#ifdef USE_ALPHAMAP

	uniform mat3 alphaMapTransform;
	varying vec2 vAlphaMapUv;

#endif
#ifdef USE_LIGHTMAP

	uniform mat3 lightMapTransform;
	varying vec2 vLightMapUv;

#endif
#ifdef USE_AOMAP

	uniform mat3 aoMapTransform;
	varying vec2 vAoMapUv;

#endif
#ifdef USE_BUMPMAP

	uniform mat3 bumpMapTransform;
	varying vec2 vBumpMapUv;

#endif
#ifdef USE_NORMALMAP

	uniform mat3 normalMapTransform;
	varying vec2 vNormalMapUv;

#endif
#ifdef USE_DISPLACEMENTMAP

	uniform mat3 displacementMapTransform;
	varying vec2 vDisplacementMapUv;

#endif
#ifdef USE_EMISSIVEMAP

	uniform mat3 emissiveMapTransform;
	varying vec2 vEmissiveMapUv;

#endif
#ifdef USE_METALNESSMAP

	uniform mat3 metalnessMapTransform;
	varying vec2 vMetalnessMapUv;

#endif
#ifdef USE_ROUGHNESSMAP

	uniform mat3 roughnessMapTransform;
	varying vec2 vRoughnessMapUv;

#endif
#ifdef USE_ANISOTROPYMAP

	uniform mat3 anisotropyMapTransform;
	varying vec2 vAnisotropyMapUv;

#endif
#ifdef USE_CLEARCOATMAP

	uniform mat3 clearcoatMapTransform;
	varying vec2 vClearcoatMapUv;

#endif
#ifdef USE_CLEARCOAT_NORMALMAP

	uniform mat3 clearcoatNormalMapTransform;
	varying vec2 vClearcoatNormalMapUv;

#endif
#ifdef USE_CLEARCOAT_ROUGHNESSMAP

	uniform mat3 clearcoatRoughnessMapTransform;
	varying vec2 vClearcoatRoughnessMapUv;

#endif
#ifdef USE_SHEEN_COLORMAP

	uniform mat3 sheenColorMapTransform;
	varying vec2 vSheenColorMapUv;

#endif
#ifdef USE_SHEEN_ROUGHNESSMAP

	uniform mat3 sheenRoughnessMapTransform;
	varying vec2 vSheenRoughnessMapUv;

#endif
#ifdef USE_IRIDESCENCEMAP

	uniform mat3 iridescenceMapTransform;
	varying vec2 vIridescenceMapUv;

#endif
#ifdef USE_IRIDESCENCE_THICKNESSMAP

	uniform mat3 iridescenceThicknessMapTransform;
	varying vec2 vIridescenceThicknessMapUv;

#endif
#ifdef USE_SPECULARMAP

	uniform mat3 specularMapTransform;
	varying vec2 vSpecularMapUv;

#endif
#ifdef USE_SPECULAR_COLORMAP

	uniform mat3 specularColorMapTransform;
	varying vec2 vSpecularColorMapUv;

#endif
#ifdef USE_SPECULAR_INTENSITYMAP

	uniform mat3 specularIntensityMapTransform;
	varying vec2 vSpecularIntensityMapUv;

#endif
#ifdef USE_TRANSMISSIONMAP

	uniform mat3 transmissionMapTransform;
	varying vec2 vTransmissionMapUv;

#endif
#ifdef USE_THICKNESSMAP

	uniform mat3 thicknessMapTransform;
	varying vec2 vThicknessMapUv;

#endif
`;var Fr=`
#ifdef UV_TILE
    attribute float uvTile;
    uniform vec2 tileCount;
    
    mat3 makeTileTransform(float uvTile) {
        float col = mod(uvTile, tileCount.x);
        float row = (tileCount.y - floor(uvTile / tileCount.x) - 1.0);
        
        return mat3(
          1.0 / tileCount.x, 0.0, 0.0,
          0.0, 1.0 / tileCount.y, 0.0, 
          col / tileCount.x, row / tileCount.y, 1.0);
    }
#else
    mat3 makeTileTransform(float uvTile) {
        return mat3(1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0);
    }
#endif

#if defined( USE_UV ) || defined( USE_ANISOTROPY )

	varying vec2 vUv;
#ifdef TILE_BLEND
    varying vec2 vUvNext;
    varying float vUvBlend;
#endif

#endif
#ifdef USE_MAP

	uniform mat3 mapTransform;
	varying vec2 vMapUv;
#ifdef TILE_BLEND
    varying vec2 vMapUvNext;
#endif

#endif
#ifdef USE_ALPHAMAP

	uniform mat3 alphaMapTransform;
	varying vec2 vAlphaMapUv;

#endif
#ifdef USE_LIGHTMAP

	uniform mat3 lightMapTransform;
	varying vec2 vLightMapUv;

#endif
#ifdef USE_AOMAP

	uniform mat3 aoMapTransform;
	varying vec2 vAoMapUv;

#endif
#ifdef USE_BUMPMAP

	uniform mat3 bumpMapTransform;
	varying vec2 vBumpMapUv;

#endif
#ifdef USE_NORMALMAP

	uniform mat3 normalMapTransform;
	varying vec2 vNormalMapUv;

#endif
#ifdef USE_DISPLACEMENTMAP

	uniform mat3 displacementMapTransform;
	varying vec2 vDisplacementMapUv;

#endif
#ifdef USE_EMISSIVEMAP

	uniform mat3 emissiveMapTransform;
	varying vec2 vEmissiveMapUv;

#endif
#ifdef USE_METALNESSMAP

	uniform mat3 metalnessMapTransform;
	varying vec2 vMetalnessMapUv;

#endif
#ifdef USE_ROUGHNESSMAP

	uniform mat3 roughnessMapTransform;
	varying vec2 vRoughnessMapUv;

#endif
#ifdef USE_ANISOTROPYMAP

	uniform mat3 anisotropyMapTransform;
	varying vec2 vAnisotropyMapUv;

#endif
#ifdef USE_CLEARCOATMAP

	uniform mat3 clearcoatMapTransform;
	varying vec2 vClearcoatMapUv;

#endif
#ifdef USE_CLEARCOAT_NORMALMAP

	uniform mat3 clearcoatNormalMapTransform;
	varying vec2 vClearcoatNormalMapUv;

#endif
#ifdef USE_CLEARCOAT_ROUGHNESSMAP

	uniform mat3 clearcoatRoughnessMapTransform;
	varying vec2 vClearcoatRoughnessMapUv;

#endif
#ifdef USE_SHEEN_COLORMAP

	uniform mat3 sheenColorMapTransform;
	varying vec2 vSheenColorMapUv;

#endif
#ifdef USE_SHEEN_ROUGHNESSMAP

	uniform mat3 sheenRoughnessMapTransform;
	varying vec2 vSheenRoughnessMapUv;

#endif
#ifdef USE_IRIDESCENCEMAP

	uniform mat3 iridescenceMapTransform;
	varying vec2 vIridescenceMapUv;

#endif
#ifdef USE_IRIDESCENCE_THICKNESSMAP

	uniform mat3 iridescenceThicknessMapTransform;
	varying vec2 vIridescenceThicknessMapUv;

#endif
#ifdef USE_SPECULARMAP

	uniform mat3 specularMapTransform;
	varying vec2 vSpecularMapUv;

#endif
#ifdef USE_SPECULAR_COLORMAP

	uniform mat3 specularColorMapTransform;
	varying vec2 vSpecularColorMapUv;

#endif
#ifdef USE_SPECULAR_INTENSITYMAP

	uniform mat3 specularIntensityMapTransform;
	varying vec2 vSpecularIntensityMapUv;

#endif
#ifdef USE_TRANSMISSIONMAP

	uniform mat3 transmissionMapTransform;
	varying vec2 vTransmissionMapUv;

#endif
#ifdef USE_THICKNESSMAP

	uniform mat3 thicknessMapTransform;
	varying vec2 vThicknessMapUv;

#endif
`;var Ar=`
#ifdef UV_TILE
    mat3 tileTransform = makeTileTransform(floor(uvTile));
    #ifdef TILE_BLEND
        mat3 nextTileTransform = makeTileTransform(ceil(uvTile));
        vUvBlend = fract(uvTile);
    #endif
#else
    mat3 tileTransform = makeTileTransform(0.0);
#endif

#if defined( USE_UV ) || defined( USE_ANISOTROPY )

vUv = (tileTransform *vec3( uv, 1 )).xy;
#if defined( TILE_BLEND ) && defined( UV_TILE )
    vUvNext = (nextTileTransform *vec3( uv, 1 )).xy;
#endif

#endif
#ifdef USE_MAP

vMapUv = ( tileTransform * (mapTransform * vec3( MAP_UV, 1 ) )).xy;
#if defined( TILE_BLEND ) && defined( UV_TILE )
    vMapUvNext = (nextTileTransform * (mapTransform * vec3( MAP_UV, 1 ))).xy;
#endif

#endif
#ifdef USE_ALPHAMAP

vAlphaMapUv = ( tileTransform * (alphaMapTransform * vec3( ALPHAMAP_UV, 1 ) )).xy;
    
#endif
#ifdef USE_LIGHTMAP

vLightMapUv = ( tileTransform * (lightMapTransform * vec3( LIGHTMAP_UV, 1 ) )).xy;

#endif
#ifdef USE_AOMAP

vAoMapUv = ( tileTransform * (aoMapTransform * vec3( AOMAP_UV, 1 ) )).xy;

#endif
#ifdef USE_BUMPMAP

vBumpMapUv = ( tileTransform * (bumpMapTransform * vec3( BUMPMAP_UV, 1 ) )).xy;

#endif
#ifdef USE_NORMALMAP

vNormalMapUv = ( tileTransform * (normalMapTransform * vec3( NORMALMAP_UV, 1 ) )).xy;

#endif
#ifdef USE_DISPLACEMENTMAP

vDisplacementMapUv = ( tileTransform * (displacementMapTransform * vec3( DISPLACEMENTMAP_UV, 1 ) )).xy;

#endif
#ifdef USE_EMISSIVEMAP

vEmissiveMapUv = ( tileTransform * (emissiveMapTransform * vec3( EMISSIVEMAP_UV, 1 ) )).xy;

#endif
#ifdef USE_METALNESSMAP

vMetalnessMapUv = ( tileTransform * (metalnessMapTransform * vec3( METALNESSMAP_UV, 1 ) )).xy;

#endif
#ifdef USE_ROUGHNESSMAP

vRoughnessMapUv = ( tileTransform * (roughnessMapTransform * vec3( ROUGHNESSMAP_UV, 1 ) )).xy;

#endif
#ifdef USE_ANISOTROPYMAP

vAnisotropyMapUv = ( tileTransform * (anisotropyMapTransform * vec3( ANISOTROPYMAP_UV, 1 ) )).xy;

#endif
#ifdef USE_CLEARCOATMAP

vClearcoatMapUv = ( tileTransform * (clearcoatMapTransform * vec3( CLEARCOATMAP_UV, 1 ) )).xy;

#endif
#ifdef USE_CLEARCOAT_NORMALMAP

vClearcoatNormalMapUv = ( tileTransform * (clearcoatNormalMapTransform * vec3( CLEARCOAT_NORMALMAP_UV, 1 ) )).xy;

#endif
#ifdef USE_CLEARCOAT_ROUGHNESSMAP

vClearcoatRoughnessMapUv = ( tileTransform * (clearcoatRoughnessMapTransform * vec3( CLEARCOAT_ROUGHNESSMAP_UV, 1 ) )).xy;

#endif
#ifdef USE_IRIDESCENCEMAP

vIridescenceMapUv = ( tileTransform * (iridescenceMapTransform * vec3( IRIDESCENCEMAP_UV, 1 ) )).xy;

#endif
#ifdef USE_IRIDESCENCE_THICKNESSMAP

vIridescenceThicknessMapUv = ( tileTransform * (iridescenceThicknessMapTransform * vec3( IRIDESCENCE_THICKNESSMAP_UV, 1 ) )).xy;

#endif
#ifdef USE_SHEEN_COLORMAP

vSheenColorMapUv = ( tileTransform * (sheenColorMapTransform * vec3( SHEEN_COLORMAP_UV, 1 ) )).xy;

#endif
#ifdef USE_SHEEN_ROUGHNESSMAP

vSheenRoughnessMapUv = ( tileTransform * (sheenRoughnessMapTransform * vec3( SHEEN_ROUGHNESSMAP_UV, 1 ) )).xy;

#endif
#ifdef USE_SPECULARMAP

vSpecularMapUv = ( tileTransform * (specularMapTransform * vec3( SPECULARMAP_UV, 1 ) )).xy;

#endif
#ifdef USE_SPECULAR_COLORMAP

vSpecularColorMapUv = ( tileTransform * (specularColorMapTransform * vec3( SPECULAR_COLORMAP_UV, 1 ) )).xy;

#endif
#ifdef USE_SPECULAR_INTENSITYMAP

vSpecularIntensityMapUv = ( tileTransform * (specularIntensityMapTransform * vec3( SPECULAR_INTENSITYMAP_UV, 1 ) )).xy;

#endif
#ifdef USE_TRANSMISSIONMAP

vTransmissionMapUv = ( tileTransform * transmissionMapTransform * vec3( TRANSMISSIONMAP_UV, 1 ) )).xy;

#endif
#ifdef USE_THICKNESSMAP

vThicknessMapUv = ( tileTransform * thicknessMapTransform * vec3( THICKNESSMAP_UV, 1 ) )).xy;

#endif

`;function Cr(){let o=Gr.ShaderChunk;o&&(o.tile_pars_vertex=Fr,o.tile_vertex=Ar,o.tile_pars_fragment=Nr,o.tile_fragment=Er,o.soft_pars_vertex=Pr,o.soft_vertex=Tr,o.soft_pars_fragment=zr,o.soft_fragment=Or)}var ee=["00","01","02","03","04","05","06","07","08","09","0a","0b","0c","0d","0e","0f","10","11","12","13","14","15","16","17","18","19","1a","1b","1c","1d","1e","1f","20","21","22","23","24","25","26","27","28","29","2a","2b","2c","2d","2e","2f","30","31","32","33","34","35","36","37","38","39","3a","3b","3c","3d","3e","3f","40","41","42","43","44","45","46","47","48","49","4a","4b","4c","4d","4e","4f","50","51","52","53","54","55","56","57","58","59","5a","5b","5c","5d","5e","5f","60","61","62","63","64","65","66","67","68","69","6a","6b","6c","6d","6e","6f","70","71","72","73","74","75","76","77","78","79","7a","7b","7c","7d","7e","7f","80","81","82","83","84","85","86","87","88","89","8a","8b","8c","8d","8e","8f","90","91","92","93","94","95","96","97","98","99","9a","9b","9c","9d","9e","9f","a0","a1","a2","a3","a4","a5","a6","a7","a8","a9","aa","ab","ac","ad","ae","af","b0","b1","b2","b3","b4","b5","b6","b7","b8","b9","ba","bb","bc","bd","be","bf","c0","c1","c2","c3","c4","c5","c6","c7","c8","c9","ca","cb","cc","cd","ce","cf","d0","d1","d2","d3","d4","d5","d6","d7","d8","d9","da","db","dc","dd","de","df","e0","e1","e2","e3","e4","e5","e6","e7","e8","e9","ea","eb","ec","ed","ee","ef","f0","f1","f2","f3","f4","f5","f6","f7","f8","f9","fa","fb","fc","fd","fe","ff"],Br=1234567,Rr=Math.PI/180,Ur=180/Math.PI;function Si(){let o=Math.random()*4294967295|0,e=Math.random()*4294967295|0,t=Math.random()*4294967295|0,r=Math.random()*4294967295|0;return(ee[o&255]+ee[o>>8&255]+ee[o>>16&255]+ee[o>>24&255]+"-"+ee[e&255]+ee[e>>8&255]+"-"+ee[e>>16&15|64]+ee[e>>24&255]+"-"+ee[t&63|128]+ee[t>>8&255]+"-"+ee[t>>16&255]+ee[t>>24&255]+ee[r&255]+ee[r>>8&255]+ee[r>>16&255]+ee[r>>24&255]).toLowerCase()}function re(o,e,t){return Math.max(e,Math.min(t,o))}function Jr(o,e){return(o%e+e)%e}function vi(o,e,t,r,i){return r+(o-e)*(i-r)/(t-e)}function Mi(o,e,t){return o!==e?(t-o)/(e-o):0}function Ir(o,e,t){return(1-t)*o+t*e}function wi(o,e,t,r){return Ir(o,e,1-Math.exp(-t*r))}function Vi(o,e=1){return e-Math.abs(Jr(o,e*2)-e)}function _i(o,e,t){return o<=e?0:o>=t?1:(o=(o-e)/(t-e),o*o*(3-2*o))}function Oi(o,e,t){return o<=e?0:o>=t?1:(o=(o-e)/(t-e),o*o*o*(o*(o*6-15)+10))}function zi(o,e){return o+Math.floor(Math.random()*(e-o+1))}function Pi(o,e){return o+Math.random()*(e-o)}function Ti(o){return o*(.5-Math.random())}function Ei(o){o!==void 0&&(Br=o);let e=Br+=1831565813;return e=Math.imul(e^e>>>15,e|1),e^=e+Math.imul(e^e>>>7,e|61),((e^e>>>14)>>>0)/4294967296}function Ni(o){return o*Rr}function Fi(o){return o*Ur}function Ai(o){return(o&o-1)===0&&o!==0}function Gi(o){return Math.pow(2,Math.ceil(Math.log(o)/Math.LN2))}function Ci(o){return Math.pow(2,Math.floor(Math.log(o)/Math.LN2))}function Bi(o,e,t,r,i){let s=Math.cos,n=Math.sin,l=s(t/2),a=n(t/2),m=s((e+r)/2),h=n((e+r)/2),u=s((e-r)/2),f=n((e-r)/2),c=s((r-e)/2),d=n((r-e)/2);switch(i){case"XYX":o.set(l*h,a*u,a*f,l*m);break;case"YZY":o.set(a*f,l*h,a*u,l*m);break;case"ZXZ":o.set(a*u,a*f,l*h,l*m);break;case"XZX":o.set(l*h,a*d,a*c,l*m);break;case"YXY":o.set(a*c,l*h,a*d,l*m);break;case"ZYZ":o.set(a*d,a*c,l*h,l*m);break;default:console.warn("../math.MathUtils: .setQuaternionFromProperEuler() encountered an unknown order: "+i)}}function Ri(o,e){switch(e.constructor){case Float32Array:return o;case Uint32Array:return o/4294967295;case Uint16Array:return o/65535;case Uint8Array:return o/255;case Int32Array:return Math.max(o/2147483647,-1);case Int16Array:return Math.max(o/32767,-1);case Int8Array:return Math.max(o/127,-1);default:throw new Error("Invalid component type.")}}function Ui(o,e){switch(e.constructor){case Float32Array:return o;case Uint32Array:return Math.round(o*4294967295);case Uint16Array:return Math.round(o*65535);case Uint8Array:return Math.round(o*255);case Int32Array:return Math.round(o*2147483647);case Int16Array:return Math.round(o*32767);case Int8Array:return Math.round(o*127);default:throw new Error("Invalid component type.")}}var ae={DEG2RAD:Rr,RAD2DEG:Ur,generateUUID:Si,clamp:re,euclideanModulo:Jr,mapLinear:vi,inverseLerp:Mi,lerp:Ir,damp:wi,pingpong:Vi,smoothstep:_i,smootherstep:Oi,randInt:zi,randFloat:Pi,randFloatSpread:Ti,seededRandom:Ei,degToRad:Ni,radToDeg:Fi,isPowerOfTwo:Ai,ceilPowerOfTwo:Gi,floorPowerOfTwo:Ci,setQuaternionFromProperEuler:Bi,normalize:Ui,denormalize:Ri};var V=class o{constructor(e=0,t=0,r=0,i=1){this.isQuaternion=!0,this._x=e,this._y=t,this._z=r,this._w=i}static slerpFlat(e,t,r,i,s,n,l){let a=r[i+0],m=r[i+1],h=r[i+2],u=r[i+3],f=s[n+0],c=s[n+1],d=s[n+2],p=s[n+3];if(l===0){e[t+0]=a,e[t+1]=m,e[t+2]=h,e[t+3]=u;return}if(l===1){e[t+0]=f,e[t+1]=c,e[t+2]=d,e[t+3]=p;return}if(u!==p||a!==f||m!==c||h!==d){let y=1-l,b=a*f+m*c+h*d+u*p,w=b>=0?1:-1,P=1-b*b;if(P>Number.EPSILON){let S=Math.sqrt(P),M=Math.atan2(S,b*w);y=Math.sin(y*M)/S,l=Math.sin(l*M)/S}let O=l*w;if(a=a*y+f*O,m=m*y+c*O,h=h*y+d*O,u=u*y+p*O,y===1-l){let S=1/Math.sqrt(a*a+m*m+h*h+u*u);a*=S,m*=S,h*=S,u*=S}}e[t]=a,e[t+1]=m,e[t+2]=h,e[t+3]=u}static multiplyQuaternionsFlat(e,t,r,i,s,n){let l=r[i],a=r[i+1],m=r[i+2],h=r[i+3],u=s[n],f=s[n+1],c=s[n+2],d=s[n+3];return e[t]=l*d+h*u+a*c-m*f,e[t+1]=a*d+h*f+m*u-l*c,e[t+2]=m*d+h*c+l*f-a*u,e[t+3]=h*d-l*u-a*f-m*c,e}get x(){return this._x}set x(e){this._x=e,this._onChangeCallback()}get y(){return this._y}set y(e){this._y=e,this._onChangeCallback()}get z(){return this._z}set z(e){this._z=e,this._onChangeCallback()}get w(){return this._w}set w(e){this._w=e,this._onChangeCallback()}set(e,t,r,i){return this._x=e,this._y=t,this._z=r,this._w=i,this._onChangeCallback(),this}clone(){return new o(this._x,this._y,this._z,this._w)}copy(e){return this._x=e.x,this._y=e.y,this._z=e.z,this._w=e.w,this._onChangeCallback(),this}setFromEuler(e,t=!0){let r=e._x,i=e._y,s=e._z,n=e._order,l=Math.cos,a=Math.sin,m=l(r/2),h=l(i/2),u=l(s/2),f=a(r/2),c=a(i/2),d=a(s/2);switch(n){case"XYZ":this._x=f*h*u+m*c*d,this._y=m*c*u-f*h*d,this._z=m*h*d+f*c*u,this._w=m*h*u-f*c*d;break;case"YXZ":this._x=f*h*u+m*c*d,this._y=m*c*u-f*h*d,this._z=m*h*d-f*c*u,this._w=m*h*u+f*c*d;break;case"ZXY":this._x=f*h*u-m*c*d,this._y=m*c*u+f*h*d,this._z=m*h*d+f*c*u,this._w=m*h*u-f*c*d;break;case"ZYX":this._x=f*h*u-m*c*d,this._y=m*c*u+f*h*d,this._z=m*h*d-f*c*u,this._w=m*h*u+f*c*d;break;case"YZX":this._x=f*h*u+m*c*d,this._y=m*c*u+f*h*d,this._z=m*h*d-f*c*u,this._w=m*h*u-f*c*d;break;case"XZY":this._x=f*h*u-m*c*d,this._y=m*c*u-f*h*d,this._z=m*h*d+f*c*u,this._w=m*h*u+f*c*d;break;default:console.warn("../math.Quaternion: .setFromEuler() encountered an unknown order: "+n)}return t===!0&&this._onChangeCallback(),this}setFromAxisAngle(e,t){let r=t/2,i=Math.sin(r);return this._x=e.x*i,this._y=e.y*i,this._z=e.z*i,this._w=Math.cos(r),this._onChangeCallback(),this}setFromRotationMatrix(e){let t=e.elements,r=t[0],i=t[4],s=t[8],n=t[1],l=t[5],a=t[9],m=t[2],h=t[6],u=t[10],f=r+l+u;if(f>0){let c=.5/Math.sqrt(f+1);this._w=.25/c,this._x=(h-a)*c,this._y=(s-m)*c,this._z=(n-i)*c}else if(r>l&&r>u){let c=2*Math.sqrt(1+r-l-u);this._w=(h-a)/c,this._x=.25*c,this._y=(i+n)/c,this._z=(s+m)/c}else if(l>u){let c=2*Math.sqrt(1+l-r-u);this._w=(s-m)/c,this._x=(i+n)/c,this._y=.25*c,this._z=(a+h)/c}else{let c=2*Math.sqrt(1+u-r-l);this._w=(n-i)/c,this._x=(s+m)/c,this._y=(a+h)/c,this._z=.25*c}return this._onChangeCallback(),this}setFromUnitVectors(e,t){let r=e.dot(t)+1;return r<Number.EPSILON?(r=0,Math.abs(e.x)>Math.abs(e.z)?(this._x=-e.y,this._y=e.x,this._z=0,this._w=r):(this._x=0,this._y=-e.z,this._z=e.y,this._w=r)):(this._x=e.y*t.z-e.z*t.y,this._y=e.z*t.x-e.x*t.z,this._z=e.x*t.y-e.y*t.x,this._w=r),this.normalize()}angleTo(e){return 2*Math.acos(Math.abs(re(this.dot(e),-1,1)))}rotateTowards(e,t){let r=this.angleTo(e);if(r===0)return this;let i=Math.min(1,t/r);return this.slerp(e,i),this}identity(){return this.set(0,0,0,1)}invert(){return this.conjugate()}conjugate(){return this._x*=-1,this._y*=-1,this._z*=-1,this._onChangeCallback(),this}dot(e){return this._x*e._x+this._y*e._y+this._z*e._z+this._w*e._w}lengthSq(){return this._x*this._x+this._y*this._y+this._z*this._z+this._w*this._w}length(){return Math.sqrt(this._x*this._x+this._y*this._y+this._z*this._z+this._w*this._w)}normalize(){let e=this.length();return e===0?(this._x=0,this._y=0,this._z=0,this._w=1):(e=1/e,this._x=this._x*e,this._y=this._y*e,this._z=this._z*e,this._w=this._w*e),this._onChangeCallback(),this}multiply(e){return this.multiplyQuaternions(this,e)}premultiply(e){return this.multiplyQuaternions(e,this)}multiplyQuaternions(e,t){let r=e._x,i=e._y,s=e._z,n=e._w,l=t._x,a=t._y,m=t._z,h=t._w;return this._x=r*h+n*l+i*m-s*a,this._y=i*h+n*a+s*l-r*m,this._z=s*h+n*m+r*a-i*l,this._w=n*h-r*l-i*a-s*m,this._onChangeCallback(),this}slerp(e,t){if(t===0)return this;if(t===1)return this.copy(e);let r=this._x,i=this._y,s=this._z,n=this._w,l=n*e._w+r*e._x+i*e._y+s*e._z;if(l<0?(this._w=-e._w,this._x=-e._x,this._y=-e._y,this._z=-e._z,l=-l):this.copy(e),l>=1)return this._w=n,this._x=r,this._y=i,this._z=s,this;let a=1-l*l;if(a<=Number.EPSILON){let c=1-t;return this._w=c*n+t*this._w,this._x=c*r+t*this._x,this._y=c*i+t*this._y,this._z=c*s+t*this._z,this.normalize(),this}let m=Math.sqrt(a),h=Math.atan2(m,l),u=Math.sin((1-t)*h)/m,f=Math.sin(t*h)/m;return this._w=n*u+this._w*f,this._x=r*u+this._x*f,this._y=i*u+this._y*f,this._z=s*u+this._z*f,this._onChangeCallback(),this}slerpQuaternions(e,t,r){return this.copy(e).slerp(t,r)}random(){let e=2*Math.PI*Math.random(),t=2*Math.PI*Math.random(),r=Math.random(),i=Math.sqrt(1-r),s=Math.sqrt(r);return this.set(i*Math.sin(e),i*Math.cos(e),s*Math.sin(t),s*Math.cos(t))}equals(e){return e._x===this._x&&e._y===this._y&&e._z===this._z&&e._w===this._w}fromArray(e,t=0){return this._x=e[t],this._y=e[t+1],this._z=e[t+2],this._w=e[t+3],this._onChangeCallback(),this}toArray(e=[],t=0){return e[t]=this._x,e[t+1]=this._y,e[t+2]=this._z,e[t+3]=this._w,e}toJSON(){return this.toArray()}_onChange(e){return this._onChangeCallback=e,this}_onChangeCallback(){}*[Symbol.iterator](){yield this._x,yield this._y,yield this._z,yield this._w}};var x=class o{constructor(e=0,t=0,r=0){this.isVector3=!0;o.prototype.isVector3=!0,this.x=e,this.y=t,this.z=r}set(e,t,r){return r===void 0&&(r=this.z),this.x=e,this.y=t,this.z=r,this}setScalar(e){return this.x=e,this.y=e,this.z=e,this}setX(e){return this.x=e,this}setY(e){return this.y=e,this}setZ(e){return this.z=e,this}setComponent(e,t){switch(e){case 0:this.x=t;break;case 1:this.y=t;break;case 2:this.z=t;break;default:throw new Error("index is out of range: "+e)}return this}getComponent(e){switch(e){case 0:return this.x;case 1:return this.y;case 2:return this.z;default:throw new Error("index is out of range: "+e)}}clone(){return new o(this.x,this.y,this.z)}copy(e){return this.x=e.x,this.y=e.y,this.z=e.z,this}add(e){return this.x+=e.x,this.y+=e.y,this.z+=e.z,this}addScalar(e){return this.x+=e,this.y+=e,this.z+=e,this}addVectors(e,t){return this.x=e.x+t.x,this.y=e.y+t.y,this.z=e.z+t.z,this}addScaledVector(e,t){return this.x+=e.x*t,this.y+=e.y*t,this.z+=e.z*t,this}sub(e){return this.x-=e.x,this.y-=e.y,this.z-=e.z,this}subScalar(e){return this.x-=e,this.y-=e,this.z-=e,this}subVectors(e,t){return this.x=e.x-t.x,this.y=e.y-t.y,this.z=e.z-t.z,this}multiply(e){return this.x*=e.x,this.y*=e.y,this.z*=e.z,this}multiplyScalar(e){return this.x*=e,this.y*=e,this.z*=e,this}multiplyVectors(e,t){return this.x=e.x*t.x,this.y=e.y*t.y,this.z=e.z*t.z,this}applyEuler(e){return this.applyQuaternion(kr.setFromEuler(e))}applyAxisAngle(e,t){return this.applyQuaternion(kr.setFromAxisAngle(e,t))}applyMatrix3(e){let t=this.x,r=this.y,i=this.z,s=e.elements;return this.x=s[0]*t+s[3]*r+s[6]*i,this.y=s[1]*t+s[4]*r+s[7]*i,this.z=s[2]*t+s[5]*r+s[8]*i,this}applyNormalMatrix(e){return this.applyMatrix3(e).normalize()}applyMatrix4(e){let t=this.x,r=this.y,i=this.z,s=e.elements,n=1/(s[3]*t+s[7]*r+s[11]*i+s[15]);return this.x=(s[0]*t+s[4]*r+s[8]*i+s[12])*n,this.y=(s[1]*t+s[5]*r+s[9]*i+s[13])*n,this.z=(s[2]*t+s[6]*r+s[10]*i+s[14])*n,this}applyQuaternion(e){let t=this.x,r=this.y,i=this.z,s=e.x,n=e.y,l=e.z,a=e.w,m=2*(n*i-l*r),h=2*(l*t-s*i),u=2*(s*r-n*t);return this.x=t+a*m+n*u-l*h,this.y=r+a*h+l*m-s*u,this.z=i+a*u+s*h-n*m,this}transformDirection(e){let t=this.x,r=this.y,i=this.z,s=e.elements;return this.x=s[0]*t+s[4]*r+s[8]*i,this.y=s[1]*t+s[5]*r+s[9]*i,this.z=s[2]*t+s[6]*r+s[10]*i,this.normalize()}divide(e){return this.x/=e.x,this.y/=e.y,this.z/=e.z,this}divideScalar(e){return this.multiplyScalar(1/e)}min(e){return this.x=Math.min(this.x,e.x),this.y=Math.min(this.y,e.y),this.z=Math.min(this.z,e.z),this}max(e){return this.x=Math.max(this.x,e.x),this.y=Math.max(this.y,e.y),this.z=Math.max(this.z,e.z),this}clamp(e,t){return this.x=Math.max(e.x,Math.min(t.x,this.x)),this.y=Math.max(e.y,Math.min(t.y,this.y)),this.z=Math.max(e.z,Math.min(t.z,this.z)),this}clampScalar(e,t){return this.x=Math.max(e,Math.min(t,this.x)),this.y=Math.max(e,Math.min(t,this.y)),this.z=Math.max(e,Math.min(t,this.z)),this}clampLength(e,t){let r=this.length();return this.divideScalar(r||1).multiplyScalar(Math.max(e,Math.min(t,r)))}floor(){return this.x=Math.floor(this.x),this.y=Math.floor(this.y),this.z=Math.floor(this.z),this}ceil(){return this.x=Math.ceil(this.x),this.y=Math.ceil(this.y),this.z=Math.ceil(this.z),this}round(){return this.x=Math.round(this.x),this.y=Math.round(this.y),this.z=Math.round(this.z),this}roundToZero(){return this.x=Math.trunc(this.x),this.y=Math.trunc(this.y),this.z=Math.trunc(this.z),this}negate(){return this.x=-this.x,this.y=-this.y,this.z=-this.z,this}dot(e){return this.x*e.x+this.y*e.y+this.z*e.z}lengthSq(){return this.x*this.x+this.y*this.y+this.z*this.z}length(){return Math.sqrt(this.x*this.x+this.y*this.y+this.z*this.z)}manhattanLength(){return Math.abs(this.x)+Math.abs(this.y)+Math.abs(this.z)}normalize(){return this.divideScalar(this.length()||1)}setLength(e){return this.normalize().multiplyScalar(e)}lerp(e,t){return this.x+=(e.x-this.x)*t,this.y+=(e.y-this.y)*t,this.z+=(e.z-this.z)*t,this}lerpVectors(e,t,r){return this.x=e.x+(t.x-e.x)*r,this.y=e.y+(t.y-e.y)*r,this.z=e.z+(t.z-e.z)*r,this}cross(e){return this.crossVectors(this,e)}crossVectors(e,t){let r=e.x,i=e.y,s=e.z,n=t.x,l=t.y,a=t.z;return this.x=i*a-s*l,this.y=s*n-r*a,this.z=r*l-i*n,this}projectOnVector(e){let t=e.lengthSq();if(t===0)return this.set(0,0,0);let r=e.dot(this)/t;return this.copy(e).multiplyScalar(r)}projectOnPlane(e){return ur.copy(this).projectOnVector(e),this.sub(ur)}reflect(e){return this.sub(ur.copy(e).multiplyScalar(2*this.dot(e)))}angleTo(e){let t=Math.sqrt(this.lengthSq()*e.lengthSq());if(t===0)return Math.PI/2;let r=this.dot(e)/t;return Math.acos(re(r,-1,1))}distanceTo(e){return Math.sqrt(this.distanceToSquared(e))}distanceToSquared(e){let t=this.x-e.x,r=this.y-e.y,i=this.z-e.z;return t*t+r*r+i*i}manhattanDistanceTo(e){return Math.abs(this.x-e.x)+Math.abs(this.y-e.y)+Math.abs(this.z-e.z)}setFromSphericalCoords(e,t,r){let i=Math.sin(t)*e;return this.x=i*Math.sin(r),this.y=Math.cos(t)*e,this.z=i*Math.cos(r),this}setFromCylindricalCoords(e,t,r){return this.x=e*Math.sin(t),this.y=r,this.z=e*Math.cos(t),this}setFromMatrixPosition(e){let t=e.elements;return this.x=t[12],this.y=t[13],this.z=t[14],this}setFromMatrixScale(e){let t=this.setFromMatrixColumn(e,0).length(),r=this.setFromMatrixColumn(e,1).length(),i=this.setFromMatrixColumn(e,2).length();return this.x=t,this.y=r,this.z=i,this}setFromMatrixColumn(e,t){return this.fromArray(e.elements,t*4)}setFromMatrix3Column(e,t){return this.fromArray(e.elements,t*3)}setFromEuler(e){return this.x=e._x,this.y=e._y,this.z=e._z,this}equals(e){return e.x===this.x&&e.y===this.y&&e.z===this.z}fromArray(e,t=0){return this.x=e[t],this.y=e[t+1],this.z=e[t+2],this}toArray(e=[],t=0){return e[t]=this.x,e[t+1]=this.y,e[t+2]=this.z,e}random(){return this.x=Math.random(),this.y=Math.random(),this.z=Math.random(),this}randomDirection(){let e=Math.random()*Math.PI*2,t=Math.random()*2-1,r=Math.sqrt(1-t*t);return this.x=r*Math.cos(e),this.y=t,this.z=r*Math.sin(e),this}abs(){return this.x=Math.abs(this.x),this.y=Math.abs(this.y),this.z=Math.abs(this.z),this}*[Symbol.iterator](){yield this.x,yield this.y,yield this.z}},ur=new x,kr=new V;var At=2e3,Lr=2001,Y=class o{constructor(e,t,r,i,s,n,l,a,m,h,u,f,c,d,p,y){this.isMatrix4=!0;o.prototype.isMatrix4=!0,this.elements=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1],e!==void 0&&this.set(e,t,r,i,s,n,l,a,m,h,u,f,c,d,p,y)}extractPosition(e){return console.warn("THREE.Matrix4: .extractPosition() has been renamed to .copyPosition()."),this.copyPosition(e)}multiplyToArray(e,t,r){return console.error("THREE.Matrix4: .multiplyToArray() has been removed."),this}setRotationFromQuaternion(e){return this.makeRotationFromQuaternion(e)}set(e,t,r,i,s,n,l,a,m,h,u,f,c,d,p,y){let b=this.elements;return b[0]=e,b[4]=t,b[8]=r,b[12]=i,b[1]=s,b[5]=n,b[9]=l,b[13]=a,b[2]=m,b[6]=h,b[10]=u,b[14]=f,b[3]=c,b[7]=d,b[11]=p,b[15]=y,this}identity(){return this.set(1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1),this}clone(){return new o().fromArray(this.elements)}copy(e){let t=this.elements,r=e.elements;return t[0]=r[0],t[1]=r[1],t[2]=r[2],t[3]=r[3],t[4]=r[4],t[5]=r[5],t[6]=r[6],t[7]=r[7],t[8]=r[8],t[9]=r[9],t[10]=r[10],t[11]=r[11],t[12]=r[12],t[13]=r[13],t[14]=r[14],t[15]=r[15],this}copyPosition(e){let t=this.elements,r=e.elements;return t[12]=r[12],t[13]=r[13],t[14]=r[14],this}setFromMatrix3(e){let t=e.elements;return this.set(t[0],t[3],t[6],0,t[1],t[4],t[7],0,t[2],t[5],t[8],0,0,0,0,1),this}extractBasis(e,t,r){return e.setFromMatrixColumn(this,0),t.setFromMatrixColumn(this,1),r.setFromMatrixColumn(this,2),this}makeBasis(e,t,r){return this.set(e.x,t.x,r.x,0,e.y,t.y,r.y,0,e.z,t.z,r.z,0,0,0,0,1),this}extractRotation(e){let t=this.elements,r=e.elements,i=1/Be.setFromMatrixColumn(e,0).length(),s=1/Be.setFromMatrixColumn(e,1).length(),n=1/Be.setFromMatrixColumn(e,2).length();return t[0]=r[0]*i,t[1]=r[1]*i,t[2]=r[2]*i,t[3]=0,t[4]=r[4]*s,t[5]=r[5]*s,t[6]=r[6]*s,t[7]=0,t[8]=r[8]*n,t[9]=r[9]*n,t[10]=r[10]*n,t[11]=0,t[12]=0,t[13]=0,t[14]=0,t[15]=1,this}makeRotationFromEuler(e){let t=this.elements,r=e.x,i=e.y,s=e.z,n=Math.cos(r),l=Math.sin(r),a=Math.cos(i),m=Math.sin(i),h=Math.cos(s),u=Math.sin(s);if(e.order==="XYZ"){let f=n*h,c=n*u,d=l*h,p=l*u;t[0]=a*h,t[4]=-a*u,t[8]=m,t[1]=c+d*m,t[5]=f-p*m,t[9]=-l*a,t[2]=p-f*m,t[6]=d+c*m,t[10]=n*a}else if(e.order==="YXZ"){let f=a*h,c=a*u,d=m*h,p=m*u;t[0]=f+p*l,t[4]=d*l-c,t[8]=n*m,t[1]=n*u,t[5]=n*h,t[9]=-l,t[2]=c*l-d,t[6]=p+f*l,t[10]=n*a}else if(e.order==="ZXY"){let f=a*h,c=a*u,d=m*h,p=m*u;t[0]=f-p*l,t[4]=-n*u,t[8]=d+c*l,t[1]=c+d*l,t[5]=n*h,t[9]=p-f*l,t[2]=-n*m,t[6]=l,t[10]=n*a}else if(e.order==="ZYX"){let f=n*h,c=n*u,d=l*h,p=l*u;t[0]=a*h,t[4]=d*m-c,t[8]=f*m+p,t[1]=a*u,t[5]=p*m+f,t[9]=c*m-d,t[2]=-m,t[6]=l*a,t[10]=n*a}else if(e.order==="YZX"){let f=n*a,c=n*m,d=l*a,p=l*m;t[0]=a*h,t[4]=p-f*u,t[8]=d*u+c,t[1]=u,t[5]=n*h,t[9]=-l*h,t[2]=-m*h,t[6]=c*u+d,t[10]=f-p*u}else if(e.order==="XZY"){let f=n*a,c=n*m,d=l*a,p=l*m;t[0]=a*h,t[4]=-u,t[8]=m*h,t[1]=f*u+p,t[5]=n*h,t[9]=c*u-d,t[2]=d*u-c,t[6]=l*h,t[10]=p*u+f}return t[3]=0,t[7]=0,t[11]=0,t[12]=0,t[13]=0,t[14]=0,t[15]=1,this}makeRotationFromQuaternion(e){return this.compose(Ji,e,Ii)}lookAt(e,t,r){let i=this.elements;return ne.subVectors(e,t),ne.lengthSq()===0&&(ne.z=1),ne.normalize(),Se.crossVectors(r,ne),Se.lengthSq()===0&&(Math.abs(r.z)===1?ne.x+=1e-4:ne.z+=1e-4,ne.normalize(),Se.crossVectors(r,ne)),Se.normalize(),Gt.crossVectors(ne,Se),i[0]=Se.x,i[4]=Gt.x,i[8]=ne.x,i[1]=Se.y,i[5]=Gt.y,i[9]=ne.y,i[2]=Se.z,i[6]=Gt.z,i[10]=ne.z,this}multiply(e){return this.multiplyMatrices(this,e)}premultiply(e){return this.multiplyMatrices(e,this)}multiplyMatrices(e,t){let r=e.elements,i=t.elements,s=this.elements,n=r[0],l=r[4],a=r[8],m=r[12],h=r[1],u=r[5],f=r[9],c=r[13],d=r[2],p=r[6],y=r[10],b=r[14],w=r[3],P=r[7],O=r[11],S=r[15],M=i[0],g=i[4],E=i[8],A=i[12],N=i[1],G=i[5],B=i[9],W=i[13],X=i[2],F=i[6],z=i[10],C=i[14],J=i[3],D=i[7],_=i[11],I=i[15];return s[0]=n*M+l*N+a*X+m*J,s[4]=n*g+l*G+a*F+m*D,s[8]=n*E+l*B+a*z+m*_,s[12]=n*A+l*W+a*C+m*I,s[1]=h*M+u*N+f*X+c*J,s[5]=h*g+u*G+f*F+c*D,s[9]=h*E+u*B+f*z+c*_,s[13]=h*A+u*W+f*C+c*I,s[2]=d*M+p*N+y*X+b*J,s[6]=d*g+p*G+y*F+b*D,s[10]=d*E+p*B+y*z+b*_,s[14]=d*A+p*W+y*C+b*I,s[3]=w*M+P*N+O*X+S*J,s[7]=w*g+P*G+O*F+S*D,s[11]=w*E+P*B+O*z+S*_,s[15]=w*A+P*W+O*C+S*I,this}multiplyScalar(e){let t=this.elements;return t[0]*=e,t[4]*=e,t[8]*=e,t[12]*=e,t[1]*=e,t[5]*=e,t[9]*=e,t[13]*=e,t[2]*=e,t[6]*=e,t[10]*=e,t[14]*=e,t[3]*=e,t[7]*=e,t[11]*=e,t[15]*=e,this}determinant(){let e=this.elements,t=e[0],r=e[4],i=e[8],s=e[12],n=e[1],l=e[5],a=e[9],m=e[13],h=e[2],u=e[6],f=e[10],c=e[14],d=e[3],p=e[7],y=e[11],b=e[15];return d*(+s*a*u-i*m*u-s*l*f+r*m*f+i*l*c-r*a*c)+p*(+t*a*c-t*m*f+s*n*f-i*n*c+i*m*h-s*a*h)+y*(+t*m*u-t*l*c-s*n*u+r*n*c+s*l*h-r*m*h)+b*(-i*l*h-t*a*u+t*l*f+i*n*u-r*n*f+r*a*h)}transpose(){let e=this.elements,t;return t=e[1],e[1]=e[4],e[4]=t,t=e[2],e[2]=e[8],e[8]=t,t=e[6],e[6]=e[9],e[9]=t,t=e[3],e[3]=e[12],e[12]=t,t=e[7],e[7]=e[13],e[13]=t,t=e[11],e[11]=e[14],e[14]=t,this}setPosition(e,t,r){let i=this.elements;return e.isVector3?(i[12]=e.x,i[13]=e.y,i[14]=e.z):(i[12]=e,i[13]=t,i[14]=r),this}invert(){let e=this.elements,t=e[0],r=e[1],i=e[2],s=e[3],n=e[4],l=e[5],a=e[6],m=e[7],h=e[8],u=e[9],f=e[10],c=e[11],d=e[12],p=e[13],y=e[14],b=e[15],w=u*y*m-p*f*m+p*a*c-l*y*c-u*a*b+l*f*b,P=d*f*m-h*y*m-d*a*c+n*y*c+h*a*b-n*f*b,O=h*p*m-d*u*m+d*l*c-n*p*c-h*l*b+n*u*b,S=d*u*a-h*p*a-d*l*f+n*p*f+h*l*y-n*u*y,M=t*w+r*P+i*O+s*S;if(M===0)return this.set(0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0);let g=1/M;return e[0]=w*g,e[1]=(p*f*s-u*y*s-p*i*c+r*y*c+u*i*b-r*f*b)*g,e[2]=(l*y*s-p*a*s+p*i*m-r*y*m-l*i*b+r*a*b)*g,e[3]=(u*a*s-l*f*s-u*i*m+r*f*m+l*i*c-r*a*c)*g,e[4]=P*g,e[5]=(h*y*s-d*f*s+d*i*c-t*y*c-h*i*b+t*f*b)*g,e[6]=(d*a*s-n*y*s-d*i*m+t*y*m+n*i*b-t*a*b)*g,e[7]=(n*f*s-h*a*s+h*i*m-t*f*m-n*i*c+t*a*c)*g,e[8]=O*g,e[9]=(d*u*s-h*p*s-d*r*c+t*p*c+h*r*b-t*u*b)*g,e[10]=(n*p*s-d*l*s+d*r*m-t*p*m-n*r*b+t*l*b)*g,e[11]=(h*l*s-n*u*s-h*r*m+t*u*m+n*r*c-t*l*c)*g,e[12]=S*g,e[13]=(h*p*i-d*u*i+d*r*f-t*p*f-h*r*y+t*u*y)*g,e[14]=(d*l*i-n*p*i-d*r*a+t*p*a+n*r*y-t*l*y)*g,e[15]=(n*u*i-h*l*i+h*r*a-t*u*a-n*r*f+t*l*f)*g,this}scale(e){let t=this.elements,r=e.x,i=e.y,s=e.z;return t[0]*=r,t[4]*=i,t[8]*=s,t[1]*=r,t[5]*=i,t[9]*=s,t[2]*=r,t[6]*=i,t[10]*=s,t[3]*=r,t[7]*=i,t[11]*=s,this}getMaxScaleOnAxis(){let e=this.elements,t=e[0]*e[0]+e[1]*e[1]+e[2]*e[2],r=e[4]*e[4]+e[5]*e[5]+e[6]*e[6],i=e[8]*e[8]+e[9]*e[9]+e[10]*e[10];return Math.sqrt(Math.max(t,r,i))}makeTranslation(e,t,r){return e.isVector3?this.set(1,0,0,e.x,0,1,0,e.y,0,0,1,e.z,0,0,0,1):this.set(1,0,0,e,0,1,0,t,0,0,1,r,0,0,0,1),this}makeRotationX(e){let t=Math.cos(e),r=Math.sin(e);return this.set(1,0,0,0,0,t,-r,0,0,r,t,0,0,0,0,1),this}makeRotationY(e){let t=Math.cos(e),r=Math.sin(e);return this.set(t,0,r,0,0,1,0,0,-r,0,t,0,0,0,0,1),this}makeRotationZ(e){let t=Math.cos(e),r=Math.sin(e);return this.set(t,-r,0,0,r,t,0,0,0,0,1,0,0,0,0,1),this}makeRotationAxis(e,t){let r=Math.cos(t),i=Math.sin(t),s=1-r,n=e.x,l=e.y,a=e.z,m=s*n,h=s*l;return this.set(m*n+r,m*l-i*a,m*a+i*l,0,m*l+i*a,h*l+r,h*a-i*n,0,m*a-i*l,h*a+i*n,s*a*a+r,0,0,0,0,1),this}makeScale(e,t,r){return this.set(e,0,0,0,0,t,0,0,0,0,r,0,0,0,0,1),this}makeShear(e,t,r,i,s,n){return this.set(1,r,s,0,e,1,n,0,t,i,1,0,0,0,0,1),this}compose(e,t,r){let i=this.elements,s=t._x,n=t._y,l=t._z,a=t._w,m=s+s,h=n+n,u=l+l,f=s*m,c=s*h,d=s*u,p=n*h,y=n*u,b=l*u,w=a*m,P=a*h,O=a*u,S=r.x,M=r.y,g=r.z;return i[0]=(1-(p+b))*S,i[1]=(c+O)*S,i[2]=(d-P)*S,i[3]=0,i[4]=(c-O)*M,i[5]=(1-(f+b))*M,i[6]=(y+w)*M,i[7]=0,i[8]=(d+P)*g,i[9]=(y-w)*g,i[10]=(1-(f+p))*g,i[11]=0,i[12]=e.x,i[13]=e.y,i[14]=e.z,i[15]=1,this}decompose(e,t,r){let i=this.elements,s=Be.set(i[0],i[1],i[2]).length(),n=Be.set(i[4],i[5],i[6]).length(),l=Be.set(i[8],i[9],i[10]).length();this.determinant()<0&&(s=-s),e.x=i[12],e.y=i[13],e.z=i[14],me.copy(this);let m=1/s,h=1/n,u=1/l;return me.elements[0]*=m,me.elements[1]*=m,me.elements[2]*=m,me.elements[4]*=h,me.elements[5]*=h,me.elements[6]*=h,me.elements[8]*=u,me.elements[9]*=u,me.elements[10]*=u,t.setFromRotationMatrix(me),r.x=s,r.y=n,r.z=l,this}makePerspective(e,t,r,i,s,n,l=At){let a=this.elements,m=2*s/(t-e),h=2*s/(r-i),u=(t+e)/(t-e),f=(r+i)/(r-i),c,d;if(l===At)c=-(n+s)/(n-s),d=-2*n*s/(n-s);else if(l===Lr)c=-n/(n-s),d=-n*s/(n-s);else throw new Error("Matrix4.makePerspective(): Invalid coordinate system: "+l);return a[0]=m,a[4]=0,a[8]=u,a[12]=0,a[1]=0,a[5]=h,a[9]=f,a[13]=0,a[2]=0,a[6]=0,a[10]=c,a[14]=d,a[3]=0,a[7]=0,a[11]=-1,a[15]=0,this}makeOrthographic(e,t,r,i,s,n,l=At){let a=this.elements,m=1/(t-e),h=1/(r-i),u=1/(n-s),f=(t+e)*m,c=(r+i)*h,d,p;if(l===At)d=(n+s)*u,p=-2*u;else if(l===Lr)d=s*u,p=-1*u;else throw new Error("../math.Matrix4.makeOrthographic(): Invalid coordinate system: "+l);return a[0]=2*m,a[4]=0,a[8]=0,a[12]=-f,a[1]=0,a[5]=2*h,a[9]=0,a[13]=-c,a[2]=0,a[6]=0,a[10]=p,a[14]=-d,a[3]=0,a[7]=0,a[11]=0,a[15]=1,this}equals(e){let t=this.elements,r=e.elements;for(let i=0;i<16;i++)if(t[i]!==r[i])return!1;return!0}fromArray(e,t=0){for(let r=0;r<16;r++)this.elements[r]=e[r+t];return this}toArray(e=[],t=0){let r=this.elements;return e[t]=r[0],e[t+1]=r[1],e[t+2]=r[2],e[t+3]=r[3],e[t+4]=r[4],e[t+5]=r[5],e[t+6]=r[6],e[t+7]=r[7],e[t+8]=r[8],e[t+9]=r[9],e[t+10]=r[10],e[t+11]=r[11],e[t+12]=r[12],e[t+13]=r[13],e[t+14]=r[14],e[t+15]=r[15],e}},Be=new x,me=new Y,Ji=new x(0,0,0),Ii=new x(1,1,1),Se=new x,Gt=new x,ne=new x;var Dr=new Y,qr=new V,Ct=class o{static{this.DEFAULT_ORDER="XYZ"}constructor(e=0,t=0,r=0,i=o.DEFAULT_ORDER){this.isEuler=!0,this._x=e,this._y=t,this._z=r,this._order=i}get x(){return this._x}set x(e){this._x=e,this._onChangeCallback()}get y(){return this._y}set y(e){this._y=e,this._onChangeCallback()}get z(){return this._z}set z(e){this._z=e,this._onChangeCallback()}get order(){return this._order}set order(e){this._order=e,this._onChangeCallback()}set(e,t,r,i=this._order){return this._x=e,this._y=t,this._z=r,this._order=i,this._onChangeCallback(),this}clone(){return new o(this._x,this._y,this._z,this._order)}copy(e){return this._x=e._x,this._y=e._y,this._z=e._z,this._order=e._order,this._onChangeCallback(),this}setFromRotationMatrix(e,t=this._order,r=!0){let i=e.elements,s=i[0],n=i[4],l=i[8],a=i[1],m=i[5],h=i[9],u=i[2],f=i[6],c=i[10];switch(t){case"XYZ":this._y=Math.asin(re(l,-1,1)),Math.abs(l)<.9999999?(this._x=Math.atan2(-h,c),this._z=Math.atan2(-n,s)):(this._x=Math.atan2(f,m),this._z=0);break;case"YXZ":this._x=Math.asin(-re(h,-1,1)),Math.abs(h)<.9999999?(this._y=Math.atan2(l,c),this._z=Math.atan2(a,m)):(this._y=Math.atan2(-u,s),this._z=0);break;case"ZXY":this._x=Math.asin(re(f,-1,1)),Math.abs(f)<.9999999?(this._y=Math.atan2(-u,c),this._z=Math.atan2(-n,m)):(this._y=0,this._z=Math.atan2(a,s));break;case"ZYX":this._y=Math.asin(-re(u,-1,1)),Math.abs(u)<.9999999?(this._x=Math.atan2(f,c),this._z=Math.atan2(a,s)):(this._x=0,this._z=Math.atan2(-n,m));break;case"YZX":this._z=Math.asin(re(a,-1,1)),Math.abs(a)<.9999999?(this._x=Math.atan2(-h,m),this._y=Math.atan2(-u,s)):(this._x=0,this._y=Math.atan2(l,c));break;case"XZY":this._z=Math.asin(-re(n,-1,1)),Math.abs(n)<.9999999?(this._x=Math.atan2(f,m),this._y=Math.atan2(l,s)):(this._x=Math.atan2(-h,c),this._y=0);break;default:console.warn("../math.Euler: .setFromRotationMatrix() encountered an unknown order: "+t)}return this._order=t,r===!0&&this._onChangeCallback(),this}setFromQuaternion(e,t,r){return Dr.makeRotationFromQuaternion(e),this.setFromRotationMatrix(Dr,t,r)}setFromVector3(e,t=this._order){return this.set(e.x,e.y,e.z,t)}reorder(e){return qr.setFromEuler(this),this.setFromQuaternion(qr,e)}equals(e){return e._x===this._x&&e._y===this._y&&e._z===this._z&&e._order===this._order}fromArray(e){return this._x=e[0],this._y=e[1],this._z=e[2],e[3]!==void 0&&(this._order=e[3]),this._onChangeCallback(),this}toArray(e=[],t=0){return e[t]=this._x,e[t+1]=this._y,e[t+2]=this._z,e[t+3]=this._order,e}_onChange(e){return this._onChangeCallback=e,this}_onChangeCallback(e){}*[Symbol.iterator](){yield this._x,yield this._y,yield this._z,yield this._order}};var ue=class o{static{this.isVector2=!0}constructor(e=0,t=0){this.x=e,this.y=t}get width(){return this.x}set width(e){this.x=e}get height(){return this.y}set height(e){this.y=e}set(e,t){return this.x=e,this.y=t,this}setScalar(e){return this.x=e,this.y=e,this}setX(e){return this.x=e,this}setY(e){return this.y=e,this}setComponent(e,t){switch(e){case 0:this.x=t;break;case 1:this.y=t;break;default:throw new Error("index is out of range: "+e)}return this}getComponent(e){switch(e){case 0:return this.x;case 1:return this.y;default:throw new Error("index is out of range: "+e)}}clone(){return new o(this.x,this.y)}copy(e){return this.x=e.x,this.y=e.y,this}add(e){return this.x+=e.x,this.y+=e.y,this}addScalar(e){return this.x+=e,this.y+=e,this}addVectors(e,t){return this.x=e.x+t.x,this.y=e.y+t.y,this}addScaledVector(e,t){return this.x+=e.x*t,this.y+=e.y*t,this}sub(e){return this.x-=e.x,this.y-=e.y,this}subScalar(e){return this.x-=e,this.y-=e,this}subVectors(e,t){return this.x=e.x-t.x,this.y=e.y-t.y,this}multiply(e){return this.x*=e.x,this.y*=e.y,this}multiplyScalar(e){return this.x*=e,this.y*=e,this}divide(e){return this.x/=e.x,this.y/=e.y,this}divideScalar(e){return this.multiplyScalar(1/e)}applyMatrix3(e){let t=this.x,r=this.y,i=e.elements;return this.x=i[0]*t+i[3]*r+i[6],this.y=i[1]*t+i[4]*r+i[7],this}min(e){return this.x=Math.min(this.x,e.x),this.y=Math.min(this.y,e.y),this}max(e){return this.x=Math.max(this.x,e.x),this.y=Math.max(this.y,e.y),this}clamp(e,t){return this.x=Math.max(e.x,Math.min(t.x,this.x)),this.y=Math.max(e.y,Math.min(t.y,this.y)),this}clampScalar(e,t){return this.x=Math.max(e,Math.min(t,this.x)),this.y=Math.max(e,Math.min(t,this.y)),this}clampLength(e,t){let r=this.length();return this.divideScalar(r||1).multiplyScalar(Math.max(e,Math.min(t,r)))}floor(){return this.x=Math.floor(this.x),this.y=Math.floor(this.y),this}ceil(){return this.x=Math.ceil(this.x),this.y=Math.ceil(this.y),this}round(){return this.x=Math.round(this.x),this.y=Math.round(this.y),this}roundToZero(){return this.x=Math.trunc(this.x),this.y=Math.trunc(this.y),this}negate(){return this.x=-this.x,this.y=-this.y,this}dot(e){return this.x*e.x+this.y*e.y}cross(e){return this.x*e.y-this.y*e.x}lengthSq(){return this.x*this.x+this.y*this.y}length(){return Math.sqrt(this.x*this.x+this.y*this.y)}manhattanLength(){return Math.abs(this.x)+Math.abs(this.y)}normalize(){return this.divideScalar(this.length()||1)}angle(){return Math.atan2(-this.y,-this.x)+Math.PI}angleTo(e){let t=Math.sqrt(this.lengthSq()*e.lengthSq());if(t===0)return Math.PI/2;let r=this.dot(e)/t;return Math.acos(re(r,-1,1))}distanceTo(e){return Math.sqrt(this.distanceToSquared(e))}distanceToSquared(e){let t=this.x-e.x,r=this.y-e.y;return t*t+r*r}manhattanDistanceTo(e){return Math.abs(this.x-e.x)+Math.abs(this.y-e.y)}setLength(e){return this.normalize().multiplyScalar(e)}lerp(e,t){return this.x+=(e.x-this.x)*t,this.y+=(e.y-this.y)*t,this}lerpVectors(e,t,r){return this.x=e.x+(t.x-e.x)*r,this.y=e.y+(t.y-e.y)*r,this}equals(e){return e.x===this.x&&e.y===this.y}fromArray(e,t=0){return this.x=e[t],this.y=e[t+1],this}toArray(e=[],t=0){return e[t]=this.x,e[t+1]=this.y,e}rotateAround(e,t){let r=Math.cos(t),i=Math.sin(t),s=this.x-e.x,n=this.y-e.y;return this.x=s*r-n*i+e.x,this.y=s*i+n*r+e.y,this}random(){return this.x=Math.random(),this.y=Math.random(),this}*[Symbol.iterator](){yield this.x,yield this.y}};var q=class o{constructor(e=0,t=0,r=0,i=1){o.prototype.isVector4=!0,this.x=e,this.y=t,this.z=r,this.w=i}get width(){return this.z}set width(e){this.z=e}get height(){return this.w}set height(e){this.w=e}set(e,t,r,i){return this.x=e,this.y=t,this.z=r,this.w=i,this}setScalar(e){return this.x=e,this.y=e,this.z=e,this.w=e,this}setX(e){return this.x=e,this}setY(e){return this.y=e,this}setZ(e){return this.z=e,this}setW(e){return this.w=e,this}setComponent(e,t){switch(e){case 0:this.x=t;break;case 1:this.y=t;break;case 2:this.z=t;break;case 3:this.w=t;break;default:throw new Error("index is out of range: "+e)}return this}getComponent(e){switch(e){case 0:return this.x;case 1:return this.y;case 2:return this.z;case 3:return this.w;default:throw new Error("index is out of range: "+e)}}clone(){return new o(this.x,this.y,this.z,this.w)}copy(e){return this.x=e.x,this.y=e.y,this.z=e.z,this.w=e.w,this}add(e){return this.x+=e.x,this.y+=e.y,this.z+=e.z,this.w+=e.w,this}addScalar(e){return this.x+=e,this.y+=e,this.z+=e,this.w+=e,this}addVectors(e,t){return this.x=e.x+t.x,this.y=e.y+t.y,this.z=e.z+t.z,this.w=e.w+t.w,this}addScaledVector(e,t){return this.x+=e.x*t,this.y+=e.y*t,this.z+=e.z*t,this.w+=e.w*t,this}sub(e){return this.x-=e.x,this.y-=e.y,this.z-=e.z,this.w-=e.w,this}subScalar(e){return this.x-=e,this.y-=e,this.z-=e,this.w-=e,this}subVectors(e,t){return this.x=e.x-t.x,this.y=e.y-t.y,this.z=e.z-t.z,this.w=e.w-t.w,this}multiply(e){return this.x*=e.x,this.y*=e.y,this.z*=e.z,this.w*=e.w,this}multiplyScalar(e){return this.x*=e,this.y*=e,this.z*=e,this.w*=e,this}applyMatrix4(e){let t=this.x,r=this.y,i=this.z,s=this.w,n=e.elements;return this.x=n[0]*t+n[4]*r+n[8]*i+n[12]*s,this.y=n[1]*t+n[5]*r+n[9]*i+n[13]*s,this.z=n[2]*t+n[6]*r+n[10]*i+n[14]*s,this.w=n[3]*t+n[7]*r+n[11]*i+n[15]*s,this}divideScalar(e){return this.multiplyScalar(1/e)}setAxisAngleFromQuaternion(e){this.w=2*Math.acos(e.w);let t=Math.sqrt(1-e.w*e.w);return t<1e-4?(this.x=1,this.y=0,this.z=0):(this.x=e.x/t,this.y=e.y/t,this.z=e.z/t),this}setAxisAngleFromRotationMatrix(e){let t,r,i,s,a=e.elements,m=a[0],h=a[4],u=a[8],f=a[1],c=a[5],d=a[9],p=a[2],y=a[6],b=a[10];if(Math.abs(h-f)<.01&&Math.abs(u-p)<.01&&Math.abs(d-y)<.01){if(Math.abs(h+f)<.1&&Math.abs(u+p)<.1&&Math.abs(d+y)<.1&&Math.abs(m+c+b-3)<.1)return this.set(1,0,0,0),this;t=Math.PI;let P=(m+1)/2,O=(c+1)/2,S=(b+1)/2,M=(h+f)/4,g=(u+p)/4,E=(d+y)/4;return P>O&&P>S?P<.01?(r=0,i=.707106781,s=.707106781):(r=Math.sqrt(P),i=M/r,s=g/r):O>S?O<.01?(r=.707106781,i=0,s=.707106781):(i=Math.sqrt(O),r=M/i,s=E/i):S<.01?(r=.707106781,i=.707106781,s=0):(s=Math.sqrt(S),r=g/s,i=E/s),this.set(r,i,s,t),this}let w=Math.sqrt((y-d)*(y-d)+(u-p)*(u-p)+(f-h)*(f-h));return Math.abs(w)<.001&&(w=1),this.x=(y-d)/w,this.y=(u-p)/w,this.z=(f-h)/w,this.w=Math.acos((m+c+b-1)/2),this}min(e){return this.x=Math.min(this.x,e.x),this.y=Math.min(this.y,e.y),this.z=Math.min(this.z,e.z),this.w=Math.min(this.w,e.w),this}max(e){return this.x=Math.max(this.x,e.x),this.y=Math.max(this.y,e.y),this.z=Math.max(this.z,e.z),this.w=Math.max(this.w,e.w),this}clamp(e,t){return this.x=Math.max(e.x,Math.min(t.x,this.x)),this.y=Math.max(e.y,Math.min(t.y,this.y)),this.z=Math.max(e.z,Math.min(t.z,this.z)),this.w=Math.max(e.w,Math.min(t.w,this.w)),this}clampScalar(e,t){return this.x=Math.max(e,Math.min(t,this.x)),this.y=Math.max(e,Math.min(t,this.y)),this.z=Math.max(e,Math.min(t,this.z)),this.w=Math.max(e,Math.min(t,this.w)),this}clampLength(e,t){let r=this.length();return this.divideScalar(r||1).multiplyScalar(Math.max(e,Math.min(t,r)))}floor(){return this.x=Math.floor(this.x),this.y=Math.floor(this.y),this.z=Math.floor(this.z),this.w=Math.floor(this.w),this}ceil(){return this.x=Math.ceil(this.x),this.y=Math.ceil(this.y),this.z=Math.ceil(this.z),this.w=Math.ceil(this.w),this}round(){return this.x=Math.round(this.x),this.y=Math.round(this.y),this.z=Math.round(this.z),this.w=Math.round(this.w),this}roundToZero(){return this.x=Math.trunc(this.x),this.y=Math.trunc(this.y),this.z=Math.trunc(this.z),this.w=Math.trunc(this.w),this}negate(){return this.x=-this.x,this.y=-this.y,this.z=-this.z,this.w=-this.w,this}dot(e){return this.x*e.x+this.y*e.y+this.z*e.z+this.w*e.w}lengthSq(){return this.x*this.x+this.y*this.y+this.z*this.z+this.w*this.w}length(){return Math.sqrt(this.x*this.x+this.y*this.y+this.z*this.z+this.w*this.w)}manhattanLength(){return Math.abs(this.x)+Math.abs(this.y)+Math.abs(this.z)+Math.abs(this.w)}normalize(){return this.divideScalar(this.length()||1)}setLength(e){return this.normalize().multiplyScalar(e)}lerp(e,t){return this.x+=(e.x-this.x)*t,this.y+=(e.y-this.y)*t,this.z+=(e.z-this.z)*t,this.w+=(e.w-this.w)*t,this}lerpVectors(e,t,r){return this.x=e.x+(t.x-e.x)*r,this.y=e.y+(t.y-e.y)*r,this.z=e.z+(t.z-e.z)*r,this.w=e.w+(t.w-e.w)*r,this}equals(e){return e.x===this.x&&e.y===this.y&&e.z===this.z&&e.w===this.w}fromArray(e,t=0){return this.x=e[t],this.y=e[t+1],this.z=e[t+2],this.w=e[t+3],this}toArray(e=[],t=0){return e[t]=this.x,e[t+1]=this.y,e[t+2]=this.z,e[t+3]=this.w,e}random(){return this.x=Math.random(),this.y=Math.random(),this.z=Math.random(),this.w=Math.random(),this}*[Symbol.iterator](){yield this.x,yield this.y,yield this.z,yield this.w}};var se=class o{constructor(e,t,r,i,s,n,l,a,m){o.prototype.isMatrix3=!0,this.elements=[1,0,0,0,1,0,0,0,1],e!==void 0&&this.set(e,t,r,i,s,n,l,a,m)}set(e,t,r,i,s,n,l,a,m){let h=this.elements;return h[0]=e,h[1]=i,h[2]=l,h[3]=t,h[4]=s,h[5]=a,h[6]=r,h[7]=n,h[8]=m,this}identity(){return this.set(1,0,0,0,1,0,0,0,1),this}copy(e){let t=this.elements,r=e.elements;return t[0]=r[0],t[1]=r[1],t[2]=r[2],t[3]=r[3],t[4]=r[4],t[5]=r[5],t[6]=r[6],t[7]=r[7],t[8]=r[8],this}extractBasis(e,t,r){return e.setFromMatrix3Column(this,0),t.setFromMatrix3Column(this,1),r.setFromMatrix3Column(this,2),this}setFromMatrix4(e){let t=e.elements;return this.set(t[0],t[4],t[8],t[1],t[5],t[9],t[2],t[6],t[10]),this}multiply(e){return this.multiplyMatrices(this,e)}premultiply(e){return this.multiplyMatrices(e,this)}multiplyMatrices(e,t){let r=e.elements,i=t.elements,s=this.elements,n=r[0],l=r[3],a=r[6],m=r[1],h=r[4],u=r[7],f=r[2],c=r[5],d=r[8],p=i[0],y=i[3],b=i[6],w=i[1],P=i[4],O=i[7],S=i[2],M=i[5],g=i[8];return s[0]=n*p+l*w+a*S,s[3]=n*y+l*P+a*M,s[6]=n*b+l*O+a*g,s[1]=m*p+h*w+u*S,s[4]=m*y+h*P+u*M,s[7]=m*b+h*O+u*g,s[2]=f*p+c*w+d*S,s[5]=f*y+c*P+d*M,s[8]=f*b+c*O+d*g,this}multiplyScalar(e){let t=this.elements;return t[0]*=e,t[3]*=e,t[6]*=e,t[1]*=e,t[4]*=e,t[7]*=e,t[2]*=e,t[5]*=e,t[8]*=e,this}determinant(){let e=this.elements,t=e[0],r=e[1],i=e[2],s=e[3],n=e[4],l=e[5],a=e[6],m=e[7],h=e[8];return t*n*h-t*l*m-r*s*h+r*l*a+i*s*m-i*n*a}invert(){let e=this.elements,t=e[0],r=e[1],i=e[2],s=e[3],n=e[4],l=e[5],a=e[6],m=e[7],h=e[8],u=h*n-l*m,f=l*a-h*s,c=m*s-n*a,d=t*u+r*f+i*c;if(d===0)return this.set(0,0,0,0,0,0,0,0,0);let p=1/d;return e[0]=u*p,e[1]=(i*m-h*r)*p,e[2]=(l*r-i*n)*p,e[3]=f*p,e[4]=(h*t-i*a)*p,e[5]=(i*s-l*t)*p,e[6]=c*p,e[7]=(r*a-m*t)*p,e[8]=(n*t-r*s)*p,this}transpose(){let e,t=this.elements;return e=t[1],t[1]=t[3],t[3]=e,e=t[2],t[2]=t[6],t[6]=e,e=t[5],t[5]=t[7],t[7]=e,this}getNormalMatrix(e){return this.setFromMatrix4(e).invert().transpose()}transposeIntoArray(e){let t=this.elements;return e[0]=t[0],e[1]=t[3],e[2]=t[6],e[3]=t[1],e[4]=t[4],e[5]=t[7],e[6]=t[2],e[7]=t[5],e[8]=t[8],this}setUvTransform(e,t,r,i,s,n,l){let a=Math.cos(s),m=Math.sin(s);return this.set(r*a,r*m,-r*(a*n+m*l)+n+e,-i*m,i*a,-i*(-m*n+a*l)+l+t,0,0,1),this}scale(e,t){return this.premultiply(cr.makeScale(e,t)),this}rotate(e){return this.premultiply(cr.makeRotation(-e)),this}translate(e,t){return this.premultiply(cr.makeTranslation(e,t)),this}makeTranslation(e,t){return e.isVector2?this.set(1,0,e.x,0,1,e.y,0,0,1):this.set(1,0,e,0,1,t,0,0,1),this}makeRotation(e){let t=Math.cos(e),r=Math.sin(e);return this.set(t,-r,0,r,t,0,0,0,1),this}makeScale(e,t){return this.set(e,0,0,0,t,0,0,0,1),this}equals(e){let t=this.elements,r=e.elements;for(let i=0;i<9;i++)if(t[i]!==r[i])return!1;return!0}fromArray(e,t=0){for(let r=0;r<9;r++)this.elements[r]=e[r+t];return this}toArray(e=[],t=0){let r=this.elements;return e[t]=r[0],e[t+1]=r[1],e[t+2]=r[2],e[t+3]=r[3],e[t+4]=r[4],e[t+5]=r[5],e[t+6]=r[6],e[t+7]=r[7],e[t+8]=r[8],e}clone(){return new o().fromArray(this.elements)}},cr=new se;var we=(i=>(i[i.Random=0]="Random",i[i.Loop=1]="Loop",i[i.PingPong=2]="PingPong",i[i.Burst=3]="Burst",i))(we||{});function le(o,e,t,r){let i;switch(o===0?e=Math.random():o===3&&r.isBursting&&(e=r.burstParticleIndex/r.burstParticleCount),t>0?i=Math.floor(e/t)*t:i=e,o){case 1:i=i%1;break;case 2:i=Math.abs(i%2-1);break}return i}var Ve=class o{constructor(e,t,r,i){this.p=[e,t,r,i]}genValue(e){let t=e*e,r=e*e*e,i=1-e,s=i*i,n=s*i;return this.p[0]*n+this.p[1]*s*e*3+this.p[2]*i*t*3+this.p[3]*r}derivativeCoefficients(e){let t=[];for(let r=e,i=r.length-1;i>0;i--){let s=[];for(let n=0;n<i;n++){let l=i*(r[n+1]-r[n]);s.push(l)}t.push(s),r=s}return t}getSlope(e){let t=this.derivativeCoefficients(this.p)[0],r=1-e,i=r*r,s=r*e*2,n=e*e;return i*t[0]+s*t[1]+n*t[2]}controlCurve(e,t){this.p[1]=e/3+this.p[0],this.p[2]=this.p[3]-t/3}hull(e){let t=this.p,r=[],i,s=0,n=0,l=0,a=[];for(a[s++]=t[0],a[s++]=t[1],a[s++]=t[2],a[s++]=t[3];t.length>1;){for(r=[],n=0,l=t.length-1;n<l;n++)i=e*t[n]+(1-e)*t[n+1],a[s++]=i,r.push(i);t=r}return a}split(e){let t=this.hull(e);return{left:new o(t[0],t[4],t[7],t[9]),right:new o(t[9],t[8],t[6],t[3]),span:t}}clone(){return new o(this.p[0],this.p[1],this.p[2],this.p[3])}toJSON(){return{p0:this.p[0],p1:this.p[1],p2:this.p[2],p3:this.p[3]}}static fromJSON(e){return new o(e.p0,e.p1,e.p2,e.p3)}};var ve=o=>({r:o.x,g:o.y,b:o.z,a:o.w}),Me=o=>new q(o.r,o.g,o.b,o.a),Qr=(o,e)=>{switch(e){case"Vector3":return new x(o.x,o.y,o.z);case"Vector4":return new q(o.x,o.y,o.z,o.w);case"Color":return new x(o.r,o.g,o.b);case"Number":return o;default:return o}},Xr=(o,e)=>{switch(e){case"Vector3":return{x:o.x,y:o.y,z:o.z};case"Vector4":return{x:o.x,y:o.y,z:o.z,w:o.w};case"Color":return{r:o.x,g:o.y,b:o.z};case"Number":return o;default:return o}};var Bt=class o{constructor(e,t){this.a=e;this.b=t;this.type="value"}startGen(e){}genColor(e,t){let r=Math.random();return t.copy(this.a).lerp(this.b,r)}toJSON(){return{type:"RandomColor",a:ve(this.a),b:ve(this.b)}}static fromJSON(e){return new o(Me(e.a),Me(e.b))}clone(){return new o(this.a.clone(),this.b.clone())}};var _e=class o{constructor(e,t){this.a=e;this.b=t;this.indexCount=-1;this.type="value"}startGen(e){this.indexCount=e.length,e.push(Math.random())}genColor(e,t){return this.indexCount===-1&&this.startGen(e),t.copy(this.a).lerp(this.b,e[this.indexCount])}toJSON(){return{type:"ColorRange",a:ve(this.a),b:ve(this.b)}}static fromJSON(e){return new o(Me(e.a),Me(e.b))}clone(){return new o(this.a.clone(),this.b.clone())}};var Oe=class o{constructor(e,t){this.subType=t,this.type="function",this.keys=e}findKey(e){let t=0,r=0,i=this.keys.length-1;for(;r+1<i;)if(t=Math.floor((r+i)/2),e<this.getStartX(t))i=t-1;else if(e>this.getEndX(t))r=t+1;else return t;for(let s=r;s<=i;s++)if(e>=this.getStartX(s)&&e<=this.getEndX(s))return s;return-1}getStartX(e){return this.keys[e][1]}getEndX(e){return e+1<this.keys.length?this.keys[e+1][1]:1}genValue(e,t){let r=this.findKey(t);return this.subType==="Number"?r===-1?this.keys[0][0]:r+1>=this.keys.length?this.keys[this.keys.length-1][0]:(this.keys[r+1][0]-this.keys[r][0])*((t-this.getStartX(r))/(this.getEndX(r)-this.getStartX(r)))+this.keys[r][0]:r===-1?e.copy(this.keys[0][0]):r+1>=this.keys.length?e.copy(this.keys[this.keys.length-1][0]):e.copy(this.keys[r][0]).lerp(this.keys[r+1][0],(t-this.getStartX(r))/(this.getEndX(r)-this.getStartX(r)))}toJSON(){let e=this.keys[0][0].constructor.name;return{type:"CLinearFunction",subType:this.subType,keys:this.keys.map(([t,r])=>({value:Xr(t,this.subType),pos:r}))}}static fromJSON(e){return new o(e.keys.map(t=>[Qr(t.value,e.subType),t.pos]),e.subType)}clone(){return this.subType==="Number"?new o(this.keys.map(([e,t])=>[e,t]),this.subType):new o(this.keys.map(([e,t])=>[e.clone(),t]),this.subType)}};var Rt=new x,ze=class o{constructor(e=[[new x(0,0,0),0],[new x(1,1,1),0]],t=[[1,0],[1,1]]){this.type="function",this.color=new Oe(e,"Color"),this.alpha=new Oe(t,"Number")}genColor(e,t,r){return this.color.genValue(Rt,r),t.set(Rt.x,Rt.y,Rt.z,this.alpha.genValue(1,r))}toJSON(){return{type:"Gradient",color:this.color.toJSON(),alpha:this.alpha.toJSON()}}static fromJSON(e){if(e.functions){let t=e.functions.map(r=>[_e.fromJSON(r.function).a,r.start]);return e.functions.length>0&&t.push([_e.fromJSON(e.functions[e.functions.length-1].function).b,1]),new o(t.map(r=>[new x(r[0].x,r[0].y,r[0].z),r[1]]),t.map(r=>[r[0].w,r[1]]))}else{let t=new o;return t.alpha=Oe.fromJSON(e.alpha),t.color=Oe.fromJSON(e.color),t}}clone(){let e=new o;return e.alpha=this.alpha.clone(),e.color=this.color.clone(),e}startGen(e){}};var dr=new q,Ut=class o{constructor(e,t){this.indexCount=0;this.type="function",this.gradient1=e,this.gradient2=t}startGen(e){this.indexCount=e.length,e.push(Math.random())}genColor(e,t,r){return this.gradient1.genColor(e,t,r),this.gradient2.genColor(e,dr,r),e&&e[this.indexCount]!==void 0?t.lerp(dr,e[this.indexCount]):t.lerp(dr,Math.random()),t}toJSON(){return{type:"RandomColorBetweenGradient",gradient1:this.gradient1.toJSON(),gradient2:this.gradient2.toJSON()}}static fromJSON(e){return new o(ze.fromJSON(e.gradient1),ze.fromJSON(e.gradient2))}clone(){return new o(this.gradient1.clone(),this.gradient2.clone())}};var Re=class o{constructor(e){this.color=e;this.type="value"}startGen(e){}genColor(e,t){return t.copy(this.color)}toJSON(){return{type:"ConstantColor",color:ve(this.color)}}static fromJSON(e){return new o(Me(e.color))}clone(){return new o(this.color.clone())}};function Ue(o){switch(o.type){case"ConstantColor":return Re.fromJSON(o);case"ColorRange":return _e.fromJSON(o);case"RandomColor":return Bt.fromJSON(o);case"Gradient":return ze.fromJSON(o);case"RandomColorBetweenGradient":return Ut.fromJSON(o);default:return new Re(new q(1,1,1,1))}}var T=class o{constructor(e){this.value=e;this.type="value"}startGen(e){}genValue(e){return this.value}toJSON(){return{type:"ConstantValue",value:this.value}}static fromJSON(e){return new o(e.value)}clone(){return new o(this.value)}};var ce=class o{constructor(e,t){this.a=e;this.b=t;this.indexCount=-1;this.type="value"}startGen(e){this.indexCount=e.length,e.push(Math.random())}genValue(e){return this.indexCount===-1&&this.startGen(e),ae.lerp(this.a,this.b,e[this.indexCount])}toJSON(){return{type:"IntervalValue",a:this.a,b:this.b}}static fromJSON(e){return new o(e.a,e.b)}clone(){return new o(this.a,this.b)}};var Jt=class{constructor(){this.functions=new Array}findFunction(e){let t=0,r=0,i=this.functions.length-1;for(;r+1<i;)if(t=Math.floor((r+i)/2),e<this.getStartX(t))i=t-1;else if(e>this.getEndX(t))r=t+1;else return t;for(let s=r;s<=i;s++)if(e>=this.functions[s][1]&&e<=this.getEndX(s))return s;return-1}getStartX(e){return this.functions[e][1]}setStartX(e,t){e>0&&(this.functions[e][1]=t)}getEndX(e){return e+1<this.functions.length?this.functions[e+1][1]:1}setEndX(e,t){e+1<this.functions.length&&(this.functions[e+1][1]=t)}insertFunction(e,t){let r=this.findFunction(e);this.functions.splice(r+1,0,[t,e])}removeFunction(e){return this.functions.splice(e,1)[0][0]}getFunction(e){return this.functions[e][0]}setFunction(e,t){this.functions[e][0]=t}get numOfFunctions(){return this.functions.length}};var Je=class o extends Jt{constructor(e=[[new Ve(0,1/3,1/3*2,1),0]]){super(),this.type="function",this.functions=e}genValue(e,t=0){let r=this.findFunction(t);return r===-1?0:this.functions[r][0].genValue((t-this.getStartX(r))/(this.getEndX(r)-this.getStartX(r)))}toSVG(e,t){if(t<1)return"";let r=["M",0,this.functions[0][0].p[0]].join(" ");for(let i=1/t;i<=1;i+=1/t)r=[r,"L",i*e,this.genValue(void 0,i)].join(" ");return r}toJSON(){return{type:"PiecewiseBezier",functions:this.functions.map(([e,t])=>({function:e.toJSON(),start:t}))}}static fromJSON(e){return new o(e.functions.map(t=>[Ve.fromJSON(t.function),t.start]))}clone(){return new o(this.functions.map(([e,t])=>[e.clone(),t]))}startGen(e){}};function v(o){switch(o.type){case"ConstantValue":return T.fromJSON(o);case"IntervalValue":return ce.fromJSON(o);case"PiecewiseBezier":return Je.fromJSON(o);default:return new T(0)}}var je=class o{constructor(){this.indexCount=0;this.type="rotation"}startGen(e){this.indexCount=e.length,e.push(new V);let t,r,i,s,n,l;do t=Math.random()*2-1,r=Math.random()*2-1,i=t*t+r*r;while(i>1);do s=Math.random()*2-1,n=Math.random()*2-1,l=s*s+n*n;while(l>1);let a=Math.sqrt((1-i)/l);e[this.indexCount].set(t,r,a*s,a*n)}genValue(e,t,r,i){return this.indexCount===-1&&this.startGen(e),t.copy(e[this.indexCount]),t}toJSON(){return{type:"RandomQuat"}}static fromJSON(e){return new o}clone(){return new o}};var Ie=class o{constructor(e,t){this.axis=e;this.angle=t;this.type="rotation"}startGen(e){this.angle.startGen(e)}genValue(e,t,r,i){return t.setFromAxisAngle(this.axis,this.angle.genValue(e,i)*r)}toJSON(){return{type:"AxisAngle",axis:{x:this.axis.x,y:this.axis.y,z:this.axis.z},angle:this.angle.toJSON()}}static fromJSON(e){return new o(new x(e.axis.x,e.axis.y,e.axis.z),v(e.angle))}clone(){return new o(this.axis.clone(),this.angle.clone())}};var It=class o{constructor(e,t,r,i){this.angleX=e;this.angleY=t;this.angleZ=r;this.type="rotation",this.eular=new Ct(0,0,0,i)}startGen(e){this.angleX.startGen(e),this.angleY.startGen(e),this.angleZ.startGen(e)}genValue(e,t,r,i){return this.eular.set(this.angleX.genValue(e,i)*r,this.angleY.genValue(e,i)*r,this.angleZ.genValue(e,i)*r),t.setFromEuler(this.eular)}toJSON(){return{type:"Euler",angleX:this.angleX.toJSON(),angleY:this.angleY.toJSON(),angleZ:this.angleZ.toJSON(),eulerOrder:this.eular.order}}static fromJSON(e){return new o(v(e.angleX),v(e.angleY),v(e.angleZ),e.eulerOrder)}clone(){return new o(this.angleX,this.angleY,this.angleZ,this.eular.order)}};function kt(o){switch(o.type){case"AxisAngle":return Ie.fromJSON(o);case"Euler":return It.fromJSON(o);case"RandomQuat":return je.fromJSON(o);default:return new je}}var xe=class o{constructor(e,t,r){this.x=e;this.y=t;this.z=r;this.type="vec3function"}startGen(e){this.x.startGen(e),this.y.startGen(e),this.z.startGen(e)}genValue(e,t,r){return t.set(this.x.genValue(e,r),this.y.genValue(e,r),this.z.genValue(e,r))}toJSON(){return{type:"Vector3Function",x:this.x.toJSON(),y:this.y.toJSON(),z:this.z.toJSON()}}static fromJSON(e){return new o(v(e.x),v(e.y),v(e.z))}clone(){return new o(this.x,this.y,this.z)}};function Hr(o){return o.type==="Vector3Function"?xe.fromJSON(o):new xe(new T(0),new T(0),new T(0))}function Pe(o){switch(o.type){case"ConstantValue":case"IntervalValue":case"PiecewiseBezier":return v(o);case"AxisAngle":case"RandomQuat":case"Euler":return kt(o);case"Vector3Function":return Hr(o);default:return new T(0)}}var et=class o{constructor(e={}){this.type="cone";this.currentValue=0;this.radius=e.radius??10,this.arc=e.arc??2*Math.PI,this.thickness=e.thickness??1,this.angle=e.angle??Math.PI/6,this.mode=e.mode??0,this.spread=e.spread??0,this.speed=e.speed??new T(1),this.memory=[]}update(e,t){0!=this.mode&&(this.currentValue+=this.speed.genValue(this.memory,e.emissionState.time/e.duration)*t)}initialize(e,t){let r=le(this.mode,this.currentValue,this.spread,t),i=ae.lerp(1-this.thickness,1,Math.random()),s=r*this.arc,n=Math.sqrt(i),l=Math.sin(s),a=Math.cos(s);e.position.x=n*a,e.position.y=n*l,e.position.z=0;let m=this.angle*n;e.velocity.set(0,0,Math.cos(m)).addScaledVector(e.position,Math.sin(m)).multiplyScalar(e.startSpeed),e.position.multiplyScalar(this.radius)}toJSON(){return{type:"cone",radius:this.radius,arc:this.arc,thickness:this.thickness,angle:this.angle,mode:this.mode,spread:this.spread,speed:this.speed.toJSON()}}static fromJSON(e){return new o({radius:e.radius,arc:e.arc,thickness:e.thickness,angle:e.angle,mode:e.mode,speed:e.speed?v(e.speed):void 0,spread:e.spread})}clone(){return new o({radius:this.radius,arc:this.arc,thickness:this.thickness,angle:this.angle,mode:this.mode,speed:this.speed.clone(),spread:this.spread})}};var tt=class o{constructor(e={}){this.type="circle";this.currentValue=0;this.radius=e.radius??10,this.arc=e.arc??2*Math.PI,this.thickness=e.thickness??1,this.mode=e.mode??0,this.spread=e.spread??0,this.speed=e.speed??new T(1),this.memory=[]}update(e,t){this.currentValue+=this.speed.genValue(this.memory,e.emissionState.time/e.duration)*t}initialize(e,t){let r=le(this.mode,this.currentValue,this.spread,t),i=ae.lerp(1-this.thickness,1,Math.random()),s=r*this.arc;e.position.x=Math.cos(s),e.position.y=Math.sin(s),e.position.z=0,e.velocity.copy(e.position).multiplyScalar(e.startSpeed),e.position.multiplyScalar(this.radius*i)}toJSON(){return{type:"circle",radius:this.radius,arc:this.arc,thickness:this.thickness,mode:this.mode,spread:this.spread,speed:this.speed.toJSON()}}static fromJSON(e){return new o({radius:e.radius,arc:e.arc,thickness:e.thickness,mode:e.mode,speed:e.speed?v(e.speed):void 0,spread:e.spread})}clone(){return new o({radius:this.radius,arc:this.arc,thickness:this.thickness,mode:this.mode,speed:this.speed.clone(),spread:this.spread})}};function rt(o,e){return Math.floor(Math.random()*(e-o))+o}var de=new x(0,1,0),fe=new x(0,0,0),Yr=new x(1,1,1),fr=new x(0,0,1);var it=class o{constructor(e={}){this.type="donut";this.currentValue=0;this.radius=e.radius??10,this.arc=e.arc??2*Math.PI,this.thickness=e.thickness??1,this.donutRadius=e.donutRadius??this.radius*.2,this.mode=e.mode??0,this.spread=e.spread??0,this.speed=e.speed??new T(1),this.memory=[],this._m1=new Y}update(e,t){0!=this.mode&&(this.currentValue+=this.speed.genValue(this.memory,e.emissionState.time/e.duration)*t)}initialize(e,t){let r=le(this.mode,this.currentValue,this.spread,t),i=Math.random(),s=ae.lerp(1-this.thickness,1,Math.random()),n=r*this.arc,l=i*Math.PI*2,a=Math.sin(n),m=Math.cos(n);if(e.position.x=this.radius*m,e.position.y=this.radius*a,e.position.z=0,e.velocity.z=this.donutRadius*s*Math.sin(l),e.velocity.x=this.donutRadius*s*Math.cos(l)*m,e.velocity.y=this.donutRadius*s*Math.cos(l)*a,e.position.add(e.velocity),e.velocity.normalize().multiplyScalar(e.startSpeed),e.rotation instanceof V){let h=e.rotation;h.x===0&&h.y===0&&h.z===0&&h.w===1&&(this._m1.lookAt(fe,e.velocity,de),e.rotation.setFromRotationMatrix(this._m1))}}toJSON(){return{type:"donut",radius:this.radius,arc:this.arc,thickness:this.thickness,donutRadius:this.donutRadius,mode:this.mode,spread:this.spread,speed:this.speed.toJSON()}}static fromJSON(e){return new o({radius:e.radius,arc:e.arc,thickness:e.thickness,donutRadius:e.donutRadius,mode:e.mode,speed:e.speed?v(e.speed):void 0,spread:e.spread})}clone(){return new o({radius:this.radius,arc:this.arc,thickness:this.thickness,donutRadius:this.donutRadius,mode:this.mode,speed:this.speed.clone(),spread:this.spread})}};var nt=class o{constructor(){this.type="point";this._m1=new Y}update(e,t){}initialize(e){let t=Math.random(),r=Math.random(),i=t*Math.PI*2,s=Math.acos(2*r-1),n=Math.cbrt(Math.random()),l=Math.sin(i),a=Math.cos(i),m=Math.sin(s),h=Math.cos(s);if(e.velocity.x=n*m*a,e.velocity.y=n*m*l,e.velocity.z=n*h,e.velocity.multiplyScalar(e.startSpeed),e.position.setScalar(0),e.rotation instanceof V){let u=e.rotation;u.x===0&&u.y===0&&u.z===0&&u.w===1&&(this._m1.lookAt(fe,e.velocity,de),e.rotation.setFromRotationMatrix(this._m1))}}toJSON(){return{type:"point"}}static fromJSON(e){return new o}clone(){return new o}};var Te=class o{constructor(e={}){this.type="sphere";this.currentValue=0;this.radius=e.radius??10,this.arc=e.arc??2*Math.PI,this.thickness=e.thickness??1,this.mode=e.mode??0,this.spread=e.spread??0,this.speed=e.speed??new T(1),this.memory=[],this._m1=new Y}update(e,t){0!=this.mode&&(this.currentValue+=this.speed.genValue(this.memory,e.emissionState.time/e.duration)*t)}initialize(e,t){let r=le(this.mode,this.currentValue,this.spread,t),i=Math.random(),s=ae.lerp(1-this.thickness,1,Math.random()),n=r*this.arc,l=Math.acos(2*i-1),a=Math.sin(n),m=Math.cos(n),h=Math.sin(l),u=Math.cos(l);if(e.position.x=h*m,e.position.y=h*a,e.position.z=u,e.velocity.copy(e.position).multiplyScalar(e.startSpeed),e.position.multiplyScalar(this.radius*s),e.rotation instanceof V){let f=e.rotation;f.x===0&&f.y===0&&f.z===0&&f.w===1&&(this._m1.lookAt(fe,e.position,de),e.rotation.setFromRotationMatrix(this._m1))}}toJSON(){return{type:"sphere",radius:this.radius,arc:this.arc,thickness:this.thickness,mode:this.mode,spread:this.spread,speed:this.speed.toJSON()}}static fromJSON(e){return new o({radius:e.radius,arc:e.arc,thickness:e.thickness,mode:e.mode,speed:e.speed?v(e.speed):void 0,spread:e.spread})}clone(){return new o({radius:this.radius,arc:this.arc,thickness:this.thickness,mode:this.mode,speed:this.speed.clone(),spread:this.spread})}};var st=class o{constructor(e={}){this.type="hemisphere";this.currentValue=0;this.radius=e.radius??10,this.arc=e.arc??2*Math.PI,this.thickness=e.thickness??1,this.mode=e.mode??0,this.spread=e.spread??0,this.speed=e.speed??new T(1),this.memory=[],this._m1=new Y}update(e,t){0!=this.mode&&(this.currentValue+=this.speed.genValue(this.memory,e.emissionState.time/e.duration)*t)}initialize(e,t){let r=le(this.mode,this.currentValue,this.spread,t),i=Math.random(),s=ae.lerp(1-this.thickness,1,Math.random()),n=r*this.arc,l=Math.acos(i),a=Math.sin(n),m=Math.cos(n),h=Math.sin(l),u=Math.cos(l);if(e.position.x=h*m,e.position.y=h*a,e.position.z=u,e.velocity.copy(e.position).multiplyScalar(e.startSpeed),e.position.multiplyScalar(this.radius*s),e.rotation instanceof V){let f=e.rotation;f.x===0&&f.y===0&&f.z===0&&f.w===1&&(this._m1.lookAt(fe,e.position,de),e.rotation.setFromRotationMatrix(this._m1))}}toJSON(){return{type:"hemisphere",radius:this.radius,arc:this.arc,thickness:this.thickness,mode:this.mode,spread:this.spread,speed:this.speed.toJSON()}}static fromJSON(e){return new o({radius:e.radius,arc:e.arc,thickness:e.thickness,mode:e.mode,speed:e.speed?v(e.speed):void 0,spread:e.spread})}clone(){return new o({radius:this.radius,arc:this.arc,thickness:this.thickness,mode:this.mode,speed:this.speed.clone(),spread:this.spread})}};var ot=class o{constructor(e={}){this.type="grid";this.width=e.width??1,this.height=e.height??1,this.column=e.column??10,this.row=e.row??10}initialize(e){let t=Math.floor(Math.random()*this.row),r=Math.floor(Math.random()*this.column);e.position.x=r*this.width/this.column-this.width/2,e.position.y=t*this.height/this.row-this.height/2,e.position.z=0,e.velocity.set(0,0,e.startSpeed)}toJSON(){return{type:"grid",width:this.width,height:this.height,column:this.column,row:this.row}}static fromJSON(e){return new o(e)}clone(){return new o({width:this.width,height:this.height,column:this.column,row:this.row})}update(e,t){}};var at=class o{constructor(e={}){this.type="rectangle";this.currentValue=0;this.width=e.width??10,this.height=e.height??10,this.thickness=e.thickness??1,this.mode=e.mode??0,this.spread=e.spread??0,this.speed=e.speed??new T(1),this.memory=[],this._m1=new Y}update(e,t){this.currentValue+=this.speed.genValue(this.memory,e.emissionState.time/e.duration)*t}initialize(e,t){let r=le(this.mode,this.currentValue,this.spread,t),i=Math.random(),s=2*(this.width+this.height),n=r*s,l,a;n<this.width?(l=n-this.width/2,a=-this.height/2):n<this.width+this.height?(l=this.width/2,a=n-this.width-this.height/2):n<2*this.width+this.height?(l=this.width/2-(n-this.width-this.height),a=this.height/2):(l=-this.width/2,a=this.height/2-(n-2*this.width-this.height));let m=Math.random(),h=1-this.thickness*m;if(e.position.x=l*h,e.position.y=a*h,e.position.z=0,e.velocity.x=l,e.velocity.y=a,e.velocity.z=0,e.velocity.normalize().multiplyScalar(e.startSpeed),e.rotation instanceof V){let u=e.rotation;u.x===0&&u.y===0&&u.z===0&&u.w===1&&(this._m1.lookAt(fe,e.velocity,de),e.rotation.setFromRotationMatrix(this._m1))}}toJSON(){return{type:"rectangle",width:this.width,height:this.height,thickness:this.thickness,mode:this.mode,spread:this.spread,speed:this.speed.toJSON()}}static fromJSON(e){return new o({width:e.width,height:e.height,thickness:e.thickness,mode:e.mode,speed:e.speed?v(e.speed):void 0,spread:e.spread})}clone(){return new o({width:this.width,height:this.height,thickness:this.thickness,mode:this.mode,speed:this.speed.clone(),spread:this.spread})}};var ke={circle:{type:"circle",params:[["radius",["number"]],["arc",["radian"]],["thickness",["number"]],["mode",["emitterMode"]],["spread",["number"]],["speed",["valueFunc","value"]]],constructor:tt,loadJSON:tt.fromJSON},cone:{type:"cone",params:[["radius",["number"]],["arc",["radian"]],["thickness",["number"]],["angle",["radian"]],["mode",["emitterMode"]],["spread",["number"]],["speed",["valueFunc","value"]]],constructor:et,loadJSON:et.fromJSON},donut:{type:"donut",params:[["radius",["number"]],["arc",["radian"]],["thickness",["number"]],["donutRadius",["number"]],["mode",["emitterMode"]],["spread",["number"]],["speed",["valueFunc","value"]]],constructor:it,loadJSON:it.fromJSON},point:{type:"point",params:[],constructor:nt,loadJSON:nt.fromJSON},sphere:{type:"sphere",params:[["radius",["number"]],["arc",["radian"]],["thickness",["number"]],["angle",["radian"]],["mode",["emitterMode"]],["spread",["number"]],["speed",["valueFunc","value"]]],constructor:Te,loadJSON:Te.fromJSON},hemisphere:{type:"hemisphere",params:[["radius",["number"]],["arc",["radian"]],["thickness",["number"]],["angle",["radian"]],["mode",["emitterMode"]],["spread",["number"]],["speed",["valueFunc","value"]]],constructor:st,loadJSON:st.fromJSON},grid:{type:"grid",params:[["width",["number"]],["height",["number"]],["rows",["number"]],["column",["number"]]],constructor:ot,loadJSON:ot.fromJSON},rectangle:{type:"rectangle",params:[["width",["number"]],["height",["number"]],["thickness",["number"]],["mode",["emitterMode"]],["spread",["number"]],["speed",["valueFunc","value"]]],constructor:at,loadJSON:at.fromJSON}};function Zr(o,e){return ke[o.type].loadJSON(o,e)}var lt=class o{constructor(e){this.color=e;this.type="ColorOverLife"}initialize(e){this.color.startGen(e.memory)}update(e,t){this.color.genColor(e.memory,e.color,e.age/e.life),e.color.x*=e.startColor.x,e.color.y*=e.startColor.y,e.color.z*=e.startColor.z,e.color.w*=e.startColor.w}frameUpdate(e){}toJSON(){return{type:this.type,color:this.color.toJSON()}}static fromJSON(e){return new o(Ue(e.color))}clone(){return new o(this.color.clone())}reset(){}};var mt=class o{constructor(e){this.angularVelocity=e;this.type="RotationOverLife"}initialize(e){typeof e.rotation=="number"&&this.angularVelocity.startGen(e.memory)}update(e,t){typeof e.rotation=="number"&&(e.rotation+=t*this.angularVelocity.genValue(e.memory,e.age/e.life))}toJSON(){return{type:this.type,angularVelocity:this.angularVelocity.toJSON()}}static fromJSON(e){return new o(v(e.angularVelocity))}frameUpdate(e){}clone(){return new o(this.angularVelocity.clone())}reset(){}};var Sm=new V,ht=class o{constructor(e){this.angularVelocity=e;this.type="Rotation3DOverLife";this.tempQuat=new V;this.tempQuat2=new V}initialize(e){e.rotation instanceof V&&(e.angularVelocity=new V,this.angularVelocity.startGen(e.memory))}update(e,t){e.rotation instanceof V&&(this.angularVelocity.genValue(e.memory,this.tempQuat,t,e.age/e.life),e.rotation.multiply(this.tempQuat))}toJSON(){return{type:this.type,angularVelocity:this.angularVelocity.toJSON()}}static fromJSON(e){return new o(kt(e.angularVelocity))}frameUpdate(e){}clone(){return new o(this.angularVelocity.clone())}reset(){}};var ut=class o{constructor(e,t,r){this.x=e;this.y=t;this.z=r;this.type="ForceOverLife";this._temp=new x;this._tempScale=new x;this._tempQ=new V}initialize(e,t){this.ps=t,this.x.startGen(e.memory),this.y.startGen(e.memory),this.z.startGen(e.memory)}update(e,t){this._temp.set(this.x.genValue(e.memory,e.age/e.life),this.y.genValue(e.memory,e.age/e.life),this.z.genValue(e.memory,e.age/e.life)),this.ps.worldSpace?e.velocity.addScaledVector(this._temp,t):(this._temp.multiply(this._tempScale).applyQuaternion(this._tempQ),e.velocity.addScaledVector(this._temp,t))}toJSON(){return{type:this.type,x:this.x.toJSON(),y:this.y.toJSON(),z:this.z.toJSON()}}static fromJSON(e){return new o(v(e.x),v(e.y),v(e.z))}frameUpdate(e){if(this.ps&&!this.ps.worldSpace){let t=this._temp,r=this._tempQ,i=this._tempScale;this.ps.emitter.matrixWorld.decompose(t,r,i),r.invert(),i.set(1/i.x,1/i.y,1/i.z)}}clone(){return new o(this.x.clone(),this.y.clone(),this.z.clone())}reset(){}};var ct=class o{constructor(e){this.size=e;this.type="SizeOverLife"}initialize(e){this.size.startGen(e.memory)}update(e){this.size instanceof xe?this.size.genValue(e.memory,e.size,e.age/e.life).multiply(e.startSize):e.size.copy(e.startSize).multiplyScalar(this.size.genValue(e.memory,e.age/e.life))}toJSON(){return{type:this.type,size:this.size.toJSON()}}static fromJSON(e){return new o(Pe(e.size))}frameUpdate(e){}clone(){return new o(this.size.clone())}reset(){}};var dt=class o{constructor(e){this.speed=e;this.type="SpeedOverLife"}initialize(e){this.speed.startGen(e.memory)}update(e){e.speedModifier=this.speed.genValue(e.memory,e.age/e.life)}toJSON(){return{type:this.type,speed:this.speed.toJSON()}}static fromJSON(e){return new o(v(e.speed))}frameUpdate(e){}clone(){return new o(this.speed.clone())}reset(){}};var ft=class o{constructor(e){this.frame=e;this.type="FrameOverLife"}initialize(e){this.frame.startGen(e.memory)}update(e,t){this.frame instanceof Je&&(e.uvTile=this.frame.genValue(e.memory,e.age/e.life))}frameUpdate(e){}toJSON(){return{type:this.type,frame:this.frame.toJSON()}}static fromJSON(e){return new o(v(e.frame))}clone(){return new o(this.frame.clone())}reset(){}};var pt=class o{constructor(e,t=new x(0,1,0)){this.orbitSpeed=e;this.axis=t;this.type="OrbitOverLife";this.temp=new x;this.rotation=new V}initialize(e){this.orbitSpeed.startGen(e.memory)}update(e,t){this.temp.copy(e.position).projectOnVector(this.axis),this.rotation.setFromAxisAngle(this.axis,this.orbitSpeed.genValue(e.memory,e.age/e.life)*t),e.position.sub(this.temp),e.position.applyQuaternion(this.rotation),e.position.add(this.temp)}frameUpdate(e){}toJSON(){return{type:this.type,orbitSpeed:this.orbitSpeed.toJSON(),axis:[this.axis.x,this.axis.y,this.axis.z]}}static fromJSON(e){return new o(v(e.orbitSpeed),e.axis?new x(e.axis[0],e.axis[1],e.axis[2]):void 0)}clone(){return new o(this.orbitSpeed.clone())}reset(){}};var yt=class{constructor(e){this.data=e,this.next=null,this.prev=null}hasPrev(){return this.prev!==null}hasNext(){return this.next!==null}};var Lt=class{constructor(){this.length=0,this.head=this.tail=null}isEmpty(){return this.head===null}clear(){this.length=0,this.head=this.tail=null}front(){return this.head===null?null:this.head.data}back(){return this.tail===null?null:this.tail.data}dequeue(){if(this.head){let e=this.head.data;return this.head=this.head.next,this.head?this.head.prev=null:this.tail=null,this.length--,e}}pop(){if(this.tail){let e=this.tail.data;return this.tail=this.tail.prev,this.tail?this.tail.next=null:this.head=null,this.length--,e}}queue(e){let t=new yt(e);this.tail||(this.tail=t),this.head&&(this.head.prev=t,t.next=this.head),this.head=t,this.length++}push(e){let t=new yt(e);this.head||(this.head=t),this.tail&&(this.tail.next=t,t.prev=this.tail),this.tail=t,this.length++}insertBefore(e,t){let r=new yt(t);r.next=e,r.prev=e.prev,r.prev!==null&&(r.prev.next=r),r.next.prev=r,e==this.head&&(this.head=r),this.length++}remove(e){if(this.head===null||this.tail===null)return;let t=this.head;for(e===this.head.data&&(this.head=this.head.next),e===this.tail.data&&(this.tail=this.tail.prev);t.next!==null&&t.data!==e;)t=t.next;t.data===e&&(t.prev!==null&&(t.prev.next=t.next),t.next!==null&&(t.next.prev=t.prev),this.length--)}*values(){let e=this.head;for(;e!==null;)yield e.data,e=e.next}};var Wr=class{constructor(){this.position=new x;this.velocity=new x;this.age=0;this.life=1;this.size=new x;this.rotation=0;this.color=new q(1,1,1,1);this.uvTile=0;this.memory=[]}get died(){return this.age>=this.life}reset(){this.memory.length=0,this.position.set(0,0,0),this.velocity.set(0,0,0),this.age=0,this.life=1,this.size.set(1,1,1),this.rotation=0,this.color.set(1,1,1,1),this.uvTile=0}},Dt=class{constructor(){this.startSpeed=0;this.startColor=new q;this.startSize=new x(1,1,1);this.position=new x;this.velocity=new x;this.age=0;this.life=1;this.size=new x(1,1,1);this.speedModifier=1;this.rotation=0;this.color=new q;this.uvTile=0;this.memory=[]}get died(){return this.age>=this.life}reset(){this.memory.length=0}},pr=class{constructor(e,t,r){this.position=e;this.size=t;this.color=r}},Ee=class{constructor(){this.startSpeed=0;this.startColor=new q;this.startSize=new x(1,1,1);this.position=new x;this.velocity=new x;this.age=0;this.life=1;this.size=new x(1,1,1);this.length=100;this.speedModifier=1;this.color=new q;this.previous=new Lt;this.uvTile=0;this.memory=[]}update(){for(this.age<=this.life?this.previous.push(new pr(this.position.clone(),this.size.x,this.color.clone())):this.previous.length>0&&this.previous.dequeue();this.previous.length>this.length;)this.previous.dequeue()}get died(){return this.age>=this.life}reset(){this.memory.length=0,this.previous.clear()}};var xt=class o{constructor(e){this.width=e;this.type="WidthOverLength"}initialize(e){this.width.startGen(e.memory)}update(e){if(e instanceof Ee){let t=e.previous.values();for(let r=0;r<e.previous.length;r++){let i=t.next();i.value.size=this.width.genValue(e.memory,(e.previous.length-r)/e.length)}}}frameUpdate(e){}toJSON(){return{type:this.type,width:this.width.toJSON()}}static fromJSON(e){return new o(v(e.width))}clone(){return new o(this.width.clone())}reset(){}};var bt=class o{constructor(e,t){this.direction=e;this.magnitude=t;this.type="ApplyForce";this.memory={data:[],dataCount:0};this.magnitudeValue=this.magnitude.genValue(this.memory)}initialize(e){}update(e,t){e.velocity.addScaledVector(this.direction,this.magnitudeValue*t)}frameUpdate(e){this.magnitudeValue=this.magnitude.genValue(this.memory)}toJSON(){return{type:this.type,direction:[this.direction.x,this.direction.y,this.direction.z],magnitude:this.magnitude.toJSON()}}static fromJSON(e){return new o(new x(e.direction[0],e.direction[1],e.direction[2]),v(e.magnitude??e.force))}clone(){return new o(this.direction.clone(),this.magnitude.clone())}reset(){}};var gt=class o{constructor(e,t){this.center=e;this.magnitude=t;this.type="GravityForce";this.temp=new x}initialize(e){}update(e,t){this.temp.copy(this.center).sub(e.position).normalize(),e.velocity.addScaledVector(this.temp,this.magnitude/e.position.distanceToSquared(this.center)*t)}frameUpdate(e){}toJSON(){return{type:this.type,center:[this.center.x,this.center.y,this.center.z],magnitude:this.magnitude}}static fromJSON(e){return new o(new x(e.center[0],e.center[1],e.center[2]),e.magnitude)}clone(){return new o(this.center.clone(),this.magnitude)}reset(){}};var St=class o{constructor(e){this.angle=e;this.type="ChangeEmitDirection";this._temp=new x;this._q=new V;this.memory={data:[],dataCount:0}}initialize(e){let t=e.velocity.length();t!=0&&(e.velocity.normalize(),e.velocity.x===0&&e.velocity.y===0?this._temp.set(0,e.velocity.z,0):this._temp.set(-e.velocity.y,e.velocity.x,0),this.angle.startGen(this.memory),this._q.setFromAxisAngle(this._temp.normalize(),this.angle.genValue(this.memory)),this._temp.copy(e.velocity),e.velocity.applyQuaternion(this._q),this._q.setFromAxisAngle(this._temp,Math.random()*Math.PI*2),e.velocity.applyQuaternion(this._q),e.velocity.setLength(t))}update(e,t){}frameUpdate(e){}toJSON(){return{type:this.type,angle:this.angle.toJSON()}}static fromJSON(e){return new o(v(e.angle))}clone(){return new o(this.angle)}reset(){}};var ki=(r=>(r[r.Death=0]="Death",r[r.Birth=1]="Birth",r[r.Frame=2]="Frame",r))(ki||{}),Ne=class o{constructor(e,t,r,i=2,s=1){this.particleSystem=e;this.useVelocityAsBasis=t;this.subParticleSystem=r;this.mode=i;this.emitProbability=s;this.type="EmitSubParticleSystem";this.q_=new V;this.v_=new x;this.v2_=new x;this.subEmissions=new Array;this.subParticleSystem&&this.subParticleSystem.system&&(this.subParticleSystem.system.onlyUsedByOther=!0)}initialize(e){}update(e,t){this.mode===2?this.emit(e,t):this.mode===1&&e.age===0?this.emit(e,t):this.mode===0&&e.age+t>=e.life&&this.emit(e,t)}emit(e,t){if(!this.subParticleSystem||Math.random()>this.emitProbability)return;let r=new Y;this.setMatrixFromParticle(r,e),this.subEmissions.push({burstParticleCount:0,burstParticleIndex:0,isBursting:!1,burstIndex:0,burstWaveIndex:0,time:0,waitEmiting:0,matrix:r,travelDistance:0,particle:e})}frameUpdate(e){if(this.subParticleSystem)for(let t=0;t<this.subEmissions.length;t++)if(this.subEmissions[t].time>=this.subParticleSystem.system.duration)this.subEmissions[t]=this.subEmissions[this.subEmissions.length-1],this.subEmissions.length=this.subEmissions.length-1,t--;else{let r=this.subEmissions[t];r.particle&&r.particle.age<r.particle.life?this.setMatrixFromParticle(r.matrix,r.particle):r.particle=void 0,this.subParticleSystem.system.emit(e,r,r.matrix)}}toJSON(){return{type:this.type,subParticleSystem:this.subParticleSystem?this.subParticleSystem.uuid:"",useVelocityAsBasis:this.useVelocityAsBasis,mode:this.mode,emitProbability:this.emitProbability}}static fromJSON(e,t){return new o(t,e.useVelocityAsBasis,e.subParticleSystem,e.mode,e.emitProbability)}clone(){return new o(this.particleSystem,this.useVelocityAsBasis,this.subParticleSystem,this.mode,this.emitProbability)}reset(){}setMatrixFromParticle(e,t){let r;if(t.rotation===void 0||this.useVelocityAsBasis)if(t.velocity.x===0&&t.velocity.y===0&&(t.velocity.z===1||t.velocity.z===0))e.set(1,0,0,t.position.x,0,1,0,t.position.y,0,0,1,t.position.z,0,0,0,1);else{this.v_.copy(fr).cross(t.velocity),this.v2_.copy(t.velocity).cross(this.v_);let i=this.v_.length(),s=this.v2_.length();e.set(this.v_.x/i,this.v2_.x/s,t.velocity.x,t.position.x,this.v_.y/i,this.v2_.y/s,t.velocity.y,t.position.y,this.v_.z/i,this.v2_.z/s,t.velocity.z,t.position.z,0,0,0,1)}else t.rotation instanceof V?r=t.rotation:(this.q_.setFromAxisAngle(fr,t.rotation),r=this.q_),e.compose(t.position,r,Yr);this.particleSystem.worldSpace||e.multiplyMatrices(this.particleSystem.emitter.matrixWorld,e)}};var Li=.5*(Math.sqrt(3)-1),vt=(3-Math.sqrt(3))/6,Di=1/3,pe=1/6,qi=(Math.sqrt(5)-1)/4,Z=(5-Math.sqrt(5))/20,Q=new Float32Array([1,1,0,-1,1,0,1,-1,0,-1,-1,0,1,0,1,-1,0,1,1,0,-1,-1,0,-1,0,1,1,0,-1,1,0,1,-1,0,-1,-1]),L=new Float32Array([0,1,1,1,0,1,1,-1,0,1,-1,1,0,1,-1,-1,0,-1,1,1,0,-1,1,-1,0,-1,-1,1,0,-1,-1,-1,1,0,1,1,1,0,1,-1,1,0,-1,1,1,0,-1,-1,-1,0,1,1,-1,0,1,-1,-1,0,-1,1,-1,0,-1,-1,1,1,0,1,1,1,0,-1,1,-1,0,1,1,-1,0,-1,-1,1,0,1,-1,1,0,-1,-1,-1,0,1,-1,-1,0,-1,1,1,1,0,1,1,-1,0,1,-1,1,0,1,-1,-1,0,-1,1,1,0,-1,1,-1,0,-1,-1,1,0,-1,-1,-1,0]),yr=class{constructor(e=Math.random){let t=typeof e=="function"?e:Xi(e);this.p=Qi(t),this.perm=new Uint8Array(512),this.permMod12=new Uint8Array(512);for(let r=0;r<512;r++)this.perm[r]=this.p[r&255],this.permMod12[r]=this.perm[r]%12}noise2D(e,t){let r=this.permMod12,i=this.perm,s=0,n=0,l=0,a=(e+t)*Li,m=Math.floor(e+a),h=Math.floor(t+a),u=(m+h)*vt,f=m-u,c=h-u,d=e-f,p=t-c,y,b;d>p?(y=1,b=0):(y=0,b=1);let w=d-y+vt,P=p-b+vt,O=d-1+2*vt,S=p-1+2*vt,M=m&255,g=h&255,E=.5-d*d-p*p;if(E>=0){let G=r[M+i[g]]*3;E*=E,s=E*E*(Q[G]*d+Q[G+1]*p)}let A=.5-w*w-P*P;if(A>=0){let G=r[M+y+i[g+b]]*3;A*=A,n=A*A*(Q[G]*w+Q[G+1]*P)}let N=.5-O*O-S*S;if(N>=0){let G=r[M+1+i[g+1]]*3;N*=N,l=N*N*(Q[G]*O+Q[G+1]*S)}return 70*(s+n+l)}noise3D(e,t,r){let i=this.permMod12,s=this.perm,n,l,a,m,h=(e+t+r)*Di,u=Math.floor(e+h),f=Math.floor(t+h),c=Math.floor(r+h),d=(u+f+c)*pe,p=u-d,y=f-d,b=c-d,w=e-p,P=t-y,O=r-b,S,M,g,E,A,N;w>=P?P>=O?(S=1,M=0,g=0,E=1,A=1,N=0):w>=O?(S=1,M=0,g=0,E=1,A=0,N=1):(S=0,M=0,g=1,E=1,A=0,N=1):P<O?(S=0,M=0,g=1,E=0,A=1,N=1):w<O?(S=0,M=1,g=0,E=0,A=1,N=1):(S=0,M=1,g=0,E=1,A=1,N=0);let G=w-S+pe,B=P-M+pe,W=O-g+pe,X=w-E+2*pe,F=P-A+2*pe,z=O-N+2*pe,C=w-1+3*pe,J=P-1+3*pe,D=O-1+3*pe,_=u&255,I=f&255,K=c&255,H=.6-w*w-P*P-O*O;if(H<0)n=0;else{let R=i[_+s[I+s[K]]]*3;H*=H,n=H*H*(Q[R]*w+Q[R+1]*P+Q[R+2]*O)}let k=.6-G*G-B*B-W*W;if(k<0)l=0;else{let R=i[_+S+s[I+M+s[K+g]]]*3;k*=k,l=k*k*(Q[R]*G+Q[R+1]*B+Q[R+2]*W)}let ie=.6-X*X-F*F-z*z;if(ie<0)a=0;else{let R=i[_+E+s[I+A+s[K+N]]]*3;ie*=ie,a=ie*ie*(Q[R]*X+Q[R+1]*F+Q[R+2]*z)}let $=.6-C*C-J*J-D*D;if($<0)m=0;else{let R=i[_+1+s[I+1+s[K+1]]]*3;$*=$,m=$*$*(Q[R]*C+Q[R+1]*J+Q[R+2]*D)}return 32*(n+l+a+m)}noise4D(e,t,r,i){let s=this.perm,n,l,a,m,h,u=(e+t+r+i)*qi,f=Math.floor(e+u),c=Math.floor(t+u),d=Math.floor(r+u),p=Math.floor(i+u),y=(f+c+d+p)*Z,b=f-y,w=c-y,P=d-y,O=p-y,S=e-b,M=t-w,g=r-P,E=i-O,A=0,N=0,G=0,B=0;S>M?A++:N++,S>g?A++:G++,S>E?A++:B++,M>g?N++:G++,M>E?N++:B++,g>E?G++:B++;let W=A>=3?1:0,X=N>=3?1:0,F=G>=3?1:0,z=B>=3?1:0,C=A>=2?1:0,J=N>=2?1:0,D=G>=2?1:0,_=B>=2?1:0,I=A>=1?1:0,K=N>=1?1:0,H=G>=1?1:0,k=B>=1?1:0,ie=S-W+Z,$=M-X+Z,R=g-F+Z,ge=E-z+Z,j=S-C+2*Z,te=M-J+2*Z,Ge=g-D+2*Z,Ce=E-_+2*Z,oe=S-I+3*Z,he=M-K+3*Z,ir=g-H+3*Z,nr=E-k+3*Z,sr=S-1+4*Z,or=M-1+4*Z,ar=g-1+4*Z,lr=E-1+4*Z,qe=f&255,Qe=c&255,Xe=d&255,He=p&255,Ye=.6-S*S-M*M-g*g-E*E;if(Ye<0)n=0;else{let U=s[qe+s[Qe+s[Xe+s[He]]]]%32*4;Ye*=Ye,n=Ye*Ye*(L[U]*S+L[U+1]*M+L[U+2]*g+L[U+3]*E)}let Ze=.6-ie*ie-$*$-R*R-ge*ge;if(Ze<0)l=0;else{let U=s[qe+W+s[Qe+X+s[Xe+F+s[He+z]]]]%32*4;Ze*=Ze,l=Ze*Ze*(L[U]*ie+L[U+1]*$+L[U+2]*R+L[U+3]*ge)}let We=.6-j*j-te*te-Ge*Ge-Ce*Ce;if(We<0)a=0;else{let U=s[qe+C+s[Qe+J+s[Xe+D+s[He+_]]]]%32*4;We*=We,a=We*We*(L[U]*j+L[U+1]*te+L[U+2]*Ge+L[U+3]*Ce)}let Ke=.6-oe*oe-he*he-ir*ir-nr*nr;if(Ke<0)m=0;else{let U=s[qe+I+s[Qe+K+s[Xe+H+s[He+k]]]]%32*4;Ke*=Ke,m=Ke*Ke*(L[U]*oe+L[U+1]*he+L[U+2]*ir+L[U+3]*nr)}let $e=.6-sr*sr-or*or-ar*ar-lr*lr;if($e<0)h=0;else{let U=s[qe+1+s[Qe+1+s[Xe+1+s[He+1]]]]%32*4;$e*=$e,h=$e*$e*(L[U]*sr+L[U+1]*or+L[U+2]*ar+L[U+3]*lr)}return 27*(n+l+a+m+h)}},qt=yr;function Qi(o){let e=new Uint8Array(256);for(let t=0;t<256;t++)e[t]=t;for(let t=0;t<255;t++){let r=t+~~(o()*(256-t)),i=e[t];e[t]=e[r],e[r]=i}return e}function Xi(o){let e=0,t=0,r=0,i=1,s=Hi();return e=s(" "),t=s(" "),r=s(" "),e-=s(o),e<0&&(e+=1),t-=s(o),t<0&&(t+=1),r-=s(o),r<0&&(r+=1),function(){let n=2091639*e+i*23283064365386963e-26;return e=t,t=r,r=n-(i=n|0)}}function Hi(){let o=4022871197;return function(e){e=e.toString();for(let t=0;t<e.length;t++){o+=e.charCodeAt(t);let r=.02519603282416938*o;o=r>>>0,r-=o,r*=o,o=r>>>0,r-=o,o+=r*4294967296}return(o>>>0)*23283064365386963e-26}}var Mt=class o{constructor(e,t,r,i){this.scale=e;this.octaves=t;this.velocityMultiplier=r;this.timeScale=i;this.type="TurbulenceField";this.generator=new qt;this.timeOffset=new x;this.temp=new x;this.temp2=new x;this.timeOffset.x=Math.random()/this.scale.x*this.timeScale.x,this.timeOffset.y=Math.random()/this.scale.y*this.timeScale.y,this.timeOffset.z=Math.random()/this.scale.z*this.timeScale.z}initialize(e){}update(e,t){let r=e.position.x/this.scale.x,i=e.position.y/this.scale.y,s=e.position.z/this.scale.z;this.temp.set(0,0,0);let n=1;for(let l=0;l<this.octaves;l++)this.temp2.set(this.generator.noise4D(r*n,i*n,s*n,this.timeOffset.x*n)/n,this.generator.noise4D(r*n,i*n,s*n,this.timeOffset.y*n)/n,this.generator.noise4D(r*n,i*n,s*n,this.timeOffset.z*n)/n),this.temp.add(this.temp2),n*=2;this.temp.multiply(this.velocityMultiplier),e.velocity.addScaledVector(this.temp,t)}toJSON(){return{type:this.type,scale:[this.scale.x,this.scale.y,this.scale.z],octaves:this.octaves,velocityMultiplier:[this.velocityMultiplier.x,this.velocityMultiplier.y,this.velocityMultiplier.z],timeScale:[this.timeScale.x,this.timeScale.y,this.timeScale.z]}}frameUpdate(e){this.timeOffset.x+=e*this.timeScale.x,this.timeOffset.y+=e*this.timeScale.y,this.timeOffset.z+=e*this.timeScale.z}static fromJSON(e){return new o(new x(e.scale[0],e.scale[1],e.scale[2]),e.octaves,new x(e.velocityMultiplier[0],e.velocityMultiplier[1],e.velocityMultiplier[2]),new x(e.timeScale[0],e.timeScale[1],e.timeScale[2]))}clone(){return new o(this.scale.clone(),this.octaves,this.velocityMultiplier.clone(),this.timeScale.clone())}reset(){}};var ye=[],xr=new x,br=new V,wt=class o{constructor(e,t,r=new T(1),i=new T(0)){this.frequency=e;this.power=t;this.positionAmount=r;this.rotationAmount=i;this.type="Noise";this.duration=0;if(ye.length===0)for(let s=0;s<100;s++)ye.push(new qt)}initialize(e){e.lastPosNoise=new x,typeof e.rotation=="number"?e.lastRotNoise=0:e.lastRotNoise=new V,e.generatorIndex=[rt(0,100),rt(0,100),rt(0,100),rt(0,100)],this.positionAmount.startGen(e.memory),this.rotationAmount.startGen(e.memory),this.frequency.startGen(e.memory),this.power.startGen(e.memory)}update(e,t){let r=this.frequency.genValue(e.memory,e.age/e.life),i=this.power.genValue(e.memory,e.age/e.life),s=this.positionAmount.genValue(e.memory,e.age/e.life),n=this.rotationAmount.genValue(e.memory,e.age/e.life);s>0&&e.lastPosNoise!==void 0&&(e.position.sub(e.lastPosNoise),xr.set(ye[e.generatorIndex[0]].noise2D(0,e.age*r)*i*s,ye[e.generatorIndex[1]].noise2D(0,e.age*r)*i*s,ye[e.generatorIndex[2]].noise2D(0,e.age*r)*i*s),e.position.add(xr),e.lastPosNoise.copy(xr)),n>0&&e.lastRotNoise!==void 0&&(typeof e.rotation=="number"?(e.rotation-=e.lastRotNoise,e.rotation+=ye[e.generatorIndex[3]].noise2D(0,e.age*r)*Math.PI*i*n):(e.lastRotNoise.invert(),e.rotation.multiply(e.lastRotNoise),br.set(ye[e.generatorIndex[0]].noise2D(0,e.age*r)*i*n,ye[e.generatorIndex[1]].noise2D(0,e.age*r)*i*n,ye[e.generatorIndex[2]].noise2D(0,e.age*r)*i*n,ye[e.generatorIndex[3]].noise2D(0,e.age*r)*i*n).normalize(),e.rotation.multiply(br),e.lastRotNoise.copy(br)))}toJSON(){return{type:this.type,frequency:this.frequency.toJSON(),power:this.power.toJSON(),positionAmount:this.positionAmount.toJSON(),rotationAmount:this.rotationAmount.toJSON()}}frameUpdate(e){this.duration+=e}static fromJSON(e){return new o(v(e.frequency),v(e.power),v(e.positionAmount),v(e.rotationAmount))}clone(){return new o(this.frequency.clone(),this.power.clone(),this.positionAmount.clone(),this.rotationAmount.clone())}reset(){}};var Vt=class o{constructor(e=0,t=0,r=new x){this.scaleX=e;this.scaleY=t;this.position=r;this.locations=[]}transform(e,t){e.x=this.locations[t%this.locations.length].x*this.scaleX+this.position.x,e.y=this.locations[t%this.locations.length].y*this.scaleY+this.position.y,e.z=this.position.z}static fromJSON(e){let t=new o(e.scaleX,e.scaleY,new x(e.position[0],e.position[1],e.position[2]));return t.locations=e.locations.map(r=>new ue(r.x,r.y)),t}clone(){let e=new o(this.scaleX,this.scaleY,this.position.clone());return e.locations=this.locations.map(t=>t.clone()),e}toJSON(){return{scaleX:this.scaleX,scaleY:this.scaleY,position:this.position,locations:this.locations.map(e=>({x:e.x,y:e.y}))}}fromImage(e,t){let r=document.createElement("canvas");r.width=e.width,r.height=e.height;let i=r.getContext("2d");if(!i)return;i.drawImage(e,0,0);let s=i.getImageData(0,0,r.width,r.height,{colorSpace:"srgb"});r.remove(),this.locations.length=0;for(let n=0;n<s.height;n++)for(let l=0;l<s.width;l++)s.data[(n*s.width+l)*4+3]>t&&this.locations.push(new ue(l,s.height-n))}};function Kr(o){return o.type==="TextureSequencer"?Vt.fromJSON(o):new Vt}var $r=class o{constructor(e){this.type="ApplySequences";this.sequencers=[];this.time=0;this.index=0;this.pCount=0;this.tempV=new x;this.delay=e}static{this.BEZIER=new Ve(0,0,1,1)}initialize(e){e.id=this.pCount,e.dst=new x,e.begin=new x,e.inMotion=!1,this.pCount++}reset(){this.time=0,this.index=0,this.pCount=0}update(e,t){let r=this.sequencers[this.index],i=e.id*this.delay;this.time>=r[0].a+i&&this.time<=r[0].b+i?(e.inMotion||(e.inMotion=!0,e.begin.copy(e.position),r[1].transform(e.dst,e.id)),e.position.lerpVectors(e.begin,e.dst,o.BEZIER.genValue((this.time-r[0].a-i)/(r[0].b-r[0].a)))):this.time>r[0].b+i&&(e.inMotion=!1)}frameUpdate(e){for(;this.index+1<this.sequencers.length&&this.time>=this.sequencers[this.index+1][0].a;)this.index++;this.time+=e}appendSequencer(e,t){this.sequencers.push([e,t])}toJSON(){return{type:this.type,delay:this.delay,sequencers:this.sequencers.map(([e,t])=>({range:e.toJSON(),sequencer:t.toJSON()}))}}static fromJSON(e){let t=new o(e.delay);return e.sequencers.forEach(r=>{t.sequencers.push([v(r.range),Kr(r.sequencer)])}),t}clone(){let e=new o(this.delay);return e.sequencers=this.sequencers.map(t=>[t[0].clone(),t[1].clone()]),e}};var ei;function Bh(o){ei=o}function Yi(){return ei}var jr=class o{constructor(e,t){this.resolver=e;this.bounce=t;this.type="ApplyCollision";this.tempV=new x}initialize(e){}update(e,t){this.resolver.resolve(e.position,this.tempV)&&e.velocity.reflect(this.tempV).multiplyScalar(this.bounce)}frameUpdate(e){}toJSON(){return{type:this.type,bounce:this.bounce}}static fromJSON(e){return new o(Yi(),e.bounce)}clone(){return new o(this.resolver,this.bounce)}reset(){}};var _t=class o{constructor(e,t){this.color=e;this.speedRange=t;this.type="ColorBySpeed"}initialize(e){this.color.startGen(e.memory)}update(e,t){let r=(e.startSpeed-this.speedRange.a)/(this.speedRange.b-this.speedRange.a);this.color.genColor(e.memory,e.color,r),e.color.x*=e.startColor.x,e.color.y*=e.startColor.y,e.color.z*=e.startColor.z,e.color.w*=e.startColor.w}frameUpdate(e){}toJSON(){return{type:this.type,color:this.color.toJSON(),speedRange:this.speedRange.toJSON()}}static fromJSON(e){return new o(Ue(e.color),ce.fromJSON(e.speedRange))}clone(){return new o(this.color.clone(),this.speedRange.clone())}reset(){}};var Ot=class o{constructor(e,t){this.size=e;this.speedRange=t;this.type="SizeBySpeed"}initialize(e){this.size.startGen(e.memory)}update(e){let t=(e.startSpeed-this.speedRange.a)/(this.speedRange.b-this.speedRange.a);this.size instanceof xe?this.size.genValue(e.memory,e.size,t).multiply(e.startSize):e.size.copy(e.startSize).multiplyScalar(this.size.genValue(e.memory,t))}toJSON(){return{type:this.type,size:this.size.toJSON(),speedRange:this.speedRange.toJSON()}}static fromJSON(e){return new o(Pe(e.size),ce.fromJSON(e.speedRange))}frameUpdate(e){}clone(){return new o(this.size.clone(),this.speedRange.clone())}reset(){}};var zt=class o{constructor(e,t){this.angularVelocity=e;this.speedRange=t;this.type="RotationBySpeed";this.tempQuat=new V}initialize(e){typeof e.rotation=="number"&&this.angularVelocity.startGen(e.memory)}update(e,t){if(typeof e.rotation=="number"){let r=(e.startSpeed-this.speedRange.a)/(this.speedRange.b-this.speedRange.a);e.rotation+=t*this.angularVelocity.genValue(e.memory,r)}}toJSON(){return{type:this.type,angularVelocity:this.angularVelocity.toJSON(),speedRange:this.speedRange.toJSON()}}static fromJSON(e){return new o(v(e.angularVelocity),ce.fromJSON(e.speedRange))}frameUpdate(e){}clone(){return new o(this.angularVelocity.clone(),this.speedRange.clone())}reset(){}};var Pt=class o{constructor(e,t){this.speed=e;this.dampen=t;this.type="LimitSpeedOverLife"}initialize(e){this.speed.startGen(e.memory)}update(e,t){let r=e.velocity.length(),i=this.speed.genValue(e.memory,e.age/e.life);if(r>i){let s=(r-i)/r;e.velocity.multiplyScalar(1-s*this.dampen*t*20)}}toJSON(){return{type:this.type,speed:this.speed.toJSON(),dampen:this.dampen}}static fromJSON(e){return new o(v(e.speed),e.dampen)}frameUpdate(e){}clone(){return new o(this.speed.clone(),this.dampen)}reset(){}};var Fe={ApplyForce:{type:"ApplyForce",constructor:bt,params:[["direction",["vec3"]],["magnitude",["value"]]],loadJSON:bt.fromJSON},Noise:{type:"Noise",constructor:wt,params:[["frequency",["value"]],["power",["value"]],["positionAmount",["value"]],["rotationAmount",["value"]]],loadJSON:wt.fromJSON},TurbulenceField:{type:"TurbulenceField",constructor:Mt,params:[["scale",["vec3"]],["octaves",["number"]],["velocityMultiplier",["vec3"]],["timeScale",["vec3"]]],loadJSON:Mt.fromJSON},GravityForce:{type:"GravityForce",constructor:gt,params:[["center",["vec3"]],["magnitude",["number"]]],loadJSON:gt.fromJSON},ColorOverLife:{type:"ColorOverLife",constructor:lt,params:[["color",["colorFunc"]]],loadJSON:lt.fromJSON},RotationOverLife:{type:"RotationOverLife",constructor:mt,params:[["angularVelocity",["value","valueFunc"]]],loadJSON:mt.fromJSON},Rotation3DOverLife:{type:"Rotation3DOverLife",constructor:ht,params:[["angularVelocity",["rotationFunc"]]],loadJSON:ht.fromJSON},SizeOverLife:{type:"SizeOverLife",constructor:ct,params:[["size",["value","valueFunc","vec3Func"]]],loadJSON:ct.fromJSON},ColorBySpeed:{type:"ColorBySpeed",constructor:_t,params:[["color",["colorFunc"]],["speedRange",["range"]]],loadJSON:_t.fromJSON},RotationBySpeed:{type:"RotationBySpeed",constructor:zt,params:[["angularVelocity",["value","valueFunc"]],["speedRange",["range"]]],loadJSON:zt.fromJSON},SizeBySpeed:{type:"SizeBySpeed",constructor:Ot,params:[["size",["value","valueFunc","vec3Func"]],["speedRange",["range"]]],loadJSON:Ot.fromJSON},SpeedOverLife:{type:"SpeedOverLife",constructor:dt,params:[["speed",["value","valueFunc"]]],loadJSON:dt.fromJSON},FrameOverLife:{type:"FrameOverLife",constructor:ft,params:[["frame",["value","valueFunc"]]],loadJSON:ft.fromJSON},ForceOverLife:{type:"ForceOverLife",constructor:ut,params:[["x",["value","valueFunc"]],["y",["value","valueFunc"]],["z",["value","valueFunc"]]],loadJSON:ut.fromJSON},OrbitOverLife:{type:"OrbitOverLife",constructor:pt,params:[["orbitSpeed",["value","valueFunc"]],["axis",["vec3"]]],loadJSON:pt.fromJSON},WidthOverLength:{type:"WidthOverLength",constructor:xt,params:[["width",["value","valueFunc"]]],loadJSON:xt.fromJSON},ChangeEmitDirection:{type:"ChangeEmitDirection",constructor:St,params:[["angle",["value"]]],loadJSON:St.fromJSON},EmitSubParticleSystem:{type:"EmitSubParticleSystem",constructor:Ne,params:[["particleSystem",["self"]],["useVelocityAsBasis",["boolean"]],["subParticleSystem",["particleSystem"]],["mode",["number"]],["emitProbability",["number"]]],loadJSON:Ne.fromJSON},LimitSpeedOverLife:{type:"LimitSpeedOverLife",constructor:Pt,params:[["speed",["value","valueFunc"]],["dampen",["number"]]],loadJSON:Pt.fromJSON}};function ti(o,e){return Fe[o.type]?Fe[o.type].loadJSON(o,e):null}var ri=[];function ii(o){if(!ri.find(t=>t.id===o.id)){o.initialize();for(let t of o.emitterShapes)ke[t.type]||(ke[t.type]=t);for(let t of o.behaviors)Fe[t.type]||(Fe[t.type]=t)}}function Ku(o){let e=ri.find(t=>t.id===o);if(e){for(let t of e.emitterShapes)ke[t.type]&&delete ke[t.type];for(let t of e.behaviors)Fe[t.type]&&delete Fe[t.type]}}import{Object3D as Zi}from "/vendor/three.module.js";var Qt=class extends Zi{constructor(t){super();this.type="ParticleEmitter";this.system=t}clone(){let t=this.system.clone();return t.emitter.copy(this,!0),t.emitter}dispose(){}extractFromCache(t){let r=[];for(let i in t){let s=t[i];delete s.metadata,r.push(s)}return r}toJSON(t,r={}){let i=this.children;this.children=this.children.filter(n=>n.type!=="ParticleSystemPreview");let s=super.toJSON(t);return this.children=i,this.system!==null&&(s.object.ps=this.system.toJSON(t,r)),s}};import{AdditiveBlending as $i,DoubleSide as ni,Layers as gr,PlaneGeometry as ji,MeshBasicMaterial as si}from "/vendor/three.module.js";import{Mesh as Wi,Layers as Ki}from "/vendor/three.module.js";var Ae=(n=>(n[n.BillBoard=0]="BillBoard",n[n.StretchedBillBoard=1]="StretchedBillBoard",n[n.Mesh=2]="Mesh",n[n.Trail=3]="Trail",n[n.HorizontalBillBoard=4]="HorizontalBillBoard",n[n.VerticalBillBoard=5]="VerticalBillBoard",n))(Ae||{}),Le=class extends Wi{constructor(t){super();this.type="VFXBatch";this.visibleSystems_=[];this.maxParticles=1e3,this.systems=new Set;let r=new Ki;r.mask=t.layers.mask;let i=t.material.clone();i.defines={},Object.assign(i.defines,t.material.defines),this.settings={instancingGeometry:t.instancingGeometry,renderMode:t.renderMode,renderOrder:t.renderOrder,material:i,uTileCount:t.uTileCount,vTileCount:t.vTileCount,blendTiles:t.blendTiles,softParticles:t.softParticles,softNearFade:t.softNearFade,softFarFade:t.softFarFade,layers:r},this.frustumCulled=!1,this.renderOrder=this.settings.renderOrder}addSystem(t){this.systems.add(t)}removeSystem(t){this.systems.delete(t)}applyDepthTexture(t){let r=this.material.uniforms.depthTexture;r&&r.value!==t&&(r.value=t,this.material.needsUpdate=!0)}getVisibleSystems(){return Array.from(this.systems).filter(t=>t.emitter.visible)}collectVisibleSystems(){let t=this.visibleSystems_;t.length=0;for(let r of this.systems)r.emitter.visible&&t.push(r);return t}};var en=new x(0,0,1),Sr=new V,tn=new x,rn=new x,$c=new x,oi=60,Xt=new ji(1,1,1,1),Ht=class o{constructor(e){this.temp=new x;this.travelDistance=0;this.normalMatrix=new se;this.memory=[];this.listeners={};this.firstTimeUpdate=!0;if(this.autoDestroy=e.autoDestroy===void 0?!1:e.autoDestroy,this.duration=e.duration??1,this.looping=e.looping===void 0?!0:e.looping,this.prewarm=e.prewarm===void 0?!1:e.prewarm,this.startLife=e.startLife??new T(5),this.startSpeed=e.startSpeed??new T(0),this.startRotation=e.startRotation??new T(0),this.startSize=e.startSize??new T(1),this.startColor=e.startColor??new Re(new q(1,1,1,1)),this.emissionOverTime=e.emissionOverTime??new T(10),this.emissionOverDistance=e.emissionOverDistance??new T(0),this.emissionBursts=e.emissionBursts??[],this.onlyUsedByOther=e.onlyUsedByOther??!1,this.emitterShape=e.shape??new Te,this.behaviors=e.behaviors??new Array,this.worldSpace=e.worldSpace??!1,this.rendererEmitterSettings=e.rendererEmitterSettings??{},e.renderMode===1){let t=this.rendererEmitterSettings;e.speedFactor!==void 0&&(t.speedFactor=e.speedFactor),t.speedFactor=t.speedFactor??0,t.lengthFactor=t.lengthFactor??0}this.rendererSettings={instancingGeometry:e.instancingGeometry??Xt,renderMode:e.renderMode??0,renderOrder:e.renderOrder??0,material:e.material,uTileCount:e.uTileCount??1,vTileCount:e.vTileCount??1,blendTiles:e.blendTiles??!1,softParticles:e.softParticles??!1,softNearFade:e.softNearFade??0,softFarFade:e.softFarFade??0,layers:e.layers??new gr},this.neededToUpdateRender=!0,this.particles=new Array,this.startTileIndex=e.startTileIndex||new T(0),this.emitter=new Qt(this),this.paused=!1,this.particleNum=0,this.emissionState={isBursting:!1,burstParticleIndex:0,burstParticleCount:0,burstIndex:0,burstWaveIndex:0,time:0,waitEmiting:0,travelDistance:0},this.emissionBursts.forEach(t=>t.count.startGen(this.memory)),this.emissionOverDistance.startGen(this.memory),this.emitEnded=!1,this.markForDestroy=!1,this.prewarmed=!1}set time(e){this.emissionState.time=e}get time(){return this.emissionState.time}get layers(){return this.rendererSettings.layers}get texture(){return this.rendererSettings.material.map}set texture(e){this.rendererSettings.material.map=e,this.neededToUpdateRender=!0}get material(){return this.rendererSettings.material}set material(e){this.rendererSettings.material=e,this.neededToUpdateRender=!0}get uTileCount(){return this.rendererSettings.uTileCount}set uTileCount(e){this.rendererSettings.uTileCount=e,this.neededToUpdateRender=!0}get vTileCount(){return this.rendererSettings.vTileCount}set vTileCount(e){this.rendererSettings.vTileCount=e,this.neededToUpdateRender=!0}get blendTiles(){return this.rendererSettings.blendTiles}set blendTiles(e){this.rendererSettings.blendTiles=e,this.neededToUpdateRender=!0}get softParticles(){return this.rendererSettings.softParticles}set softParticles(e){this.rendererSettings.softParticles=e,this.neededToUpdateRender=!0}get softNearFade(){return this.rendererSettings.softNearFade}set softNearFade(e){this.rendererSettings.softNearFade=e,this.neededToUpdateRender=!0}get softFarFade(){return this.rendererSettings.softFarFade}set softFarFade(e){this.rendererSettings.softFarFade=e,this.neededToUpdateRender=!0}get instancingGeometry(){return this.rendererSettings.instancingGeometry}set instancingGeometry(e){this.restart(),this.particles.length=0,this.rendererSettings.instancingGeometry=e,this.neededToUpdateRender=!0}get renderMode(){return this.rendererSettings.renderMode}set renderMode(e){if(this.rendererSettings.renderMode!==e){let t=!1;switch(this.rendererSettings.renderMode===3&&(t=!0),this.rendererSettings.renderMode===2&&(this.startRotation=new T(0)),e){case 3:this.rendererEmitterSettings={startLength:new T(30),followLocalOrigin:!1},t=!0;break;case 2:this.rendererEmitterSettings={geometry:Xt},this.startRotation=new Ie(new x(0,1,0),new T(0));break;case 1:this.rendererEmitterSettings={speedFactor:0,lengthFactor:2},this.rendererSettings.instancingGeometry=Xt;break;case 0:case 5:case 4:this.rendererEmitterSettings={},this.rendererSettings.instancingGeometry=Xt;break}this.rendererSettings.renderMode=e,t&&(this.restart(),this.particles.length=0),this.neededToUpdateRender=!0}}get renderOrder(){return this.rendererSettings.renderOrder}set renderOrder(e){this.rendererSettings.renderOrder=e,this.neededToUpdateRender=!0}get blending(){return this.rendererSettings.material.blending}set blending(e){this.rendererSettings.material.blending=e,this.neededToUpdateRender=!0}pause(){this.paused=!0}play(){this.paused=!1}stop(){this.restart(),this.pause()}spawn(e,t,r){Sr.setFromRotationMatrix(r);let i=tn,s=Sr,n=rn;r.decompose(i,s,n);for(let l=0;l<e;l++){for(t.burstParticleIndex=l,this.particleNum++;this.particles.length<this.particleNum;)this.rendererSettings.renderMode===3?this.particles.push(new Ee):this.particles.push(new Dt);let a=this.particles[this.particleNum-1];if(a.reset(),a.speedModifier=1,this.startColor.startGen(a.memory),this.startColor.genColor(a.memory,a.startColor,this.emissionState.time),a.color.copy(a.startColor),this.startSpeed.startGen(a.memory),a.startSpeed=this.startSpeed.genValue(a.memory,t.time/this.duration),this.startLife.startGen(a.memory),a.life=this.startLife.genValue(a.memory,t.time/this.duration),a.age=0,this.startSize.startGen(a.memory),this.startSize.type==="vec3function")this.startSize.genValue(a.memory,a.startSize,t.time/this.duration);else{let m=this.startSize.genValue(a.memory,t.time/this.duration);a.startSize.set(m,m,m)}if(this.startTileIndex.startGen(a.memory),a.uvTile=this.startTileIndex.genValue(a.memory),a.size.copy(a.startSize),this.rendererSettings.renderMode===2||this.rendererSettings.renderMode===0||this.rendererSettings.renderMode===5||this.rendererSettings.renderMode===4||this.rendererSettings.renderMode===1){let m=a;this.startRotation.startGen(a.memory),this.rendererSettings.renderMode===2?(m.rotation instanceof V||(m.rotation=new V),this.startRotation.type==="rotation"?this.startRotation.genValue(a.memory,m.rotation,1,t.time/this.duration):m.rotation.setFromAxisAngle(en,this.startRotation.genValue(m.memory,t.time/this.duration))):this.startRotation.type==="rotation"?m.rotation=0:m.rotation=this.startRotation.genValue(m.memory,t.time/this.duration)}else if(this.rendererSettings.renderMode===3){let m=a;this.rendererEmitterSettings.startLength.startGen(m.memory),m.length=this.rendererEmitterSettings.startLength.genValue(m.memory,t.time/this.duration)}if(this.emitterShape.initialize(a,t),this.rendererSettings.renderMode===3&&this.rendererEmitterSettings.followLocalOrigin){let m=a;m.localPosition=new x().copy(m.position)}this.worldSpace?(a.position.applyMatrix4(r),a.startSize.multiply(n).abs(),a.size.copy(a.startSize),a.velocity.multiply(n).applyMatrix3(this.normalMatrix),a.rotation&&a.rotation instanceof V&&a.rotation.multiplyQuaternions(Sr,a.rotation)):this.onlyUsedByOther&&(a.parentMatrix=r);for(let m=0;m<this.behaviors.length;m++)this.behaviors[m].initialize(a,this)}}endEmit(){this.emitEnded=!0,this.autoDestroy&&(this.markForDestroy=!0),this.fire({type:"emitEnd",particleSystem:this})}dispose(){this._renderer&&this._renderer.deleteSystem(this),this.emitter.dispose(),this.emitter.parent&&this.emitter.parent.remove(this.emitter),this.fire({type:"destroy",particleSystem:this})}restart(){this.memory.length=0,this.paused=!1,this.particleNum=0,this.emissionState.isBursting=!1,this.emissionState.burstIndex=0,this.emissionState.burstWaveIndex=0,this.emissionState.time=0,this.emissionState.waitEmiting=0,this.behaviors.forEach(e=>{e.reset()}),this.emitEnded=!1,this.markForDestroy=!1,this.prewarmed=!1,this.emissionBursts.forEach(e=>e.count.startGen(this.memory)),this.emissionOverDistance.startGen(this.memory)}update(e){if(this.paused)return;let t=this.emitter;for(;t.parent;)t=t.parent;if(t.type!=="Scene"){this.dispose();return}if(this.firstTimeUpdate&&(this.firstTimeUpdate=!1,this.emitter.updateWorldMatrix(!0,!1)),this.emitEnded&&this.particleNum===0){this.markForDestroy&&this.emitter.parent&&this.dispose();return}if(this.looping&&this.prewarm&&!this.prewarmed){this.prewarmed=!0;for(let r=0;r<this.duration*oi;r++)this.update(1/oi)}e>.1&&(e=.1),this.neededToUpdateRender&&(this._renderer&&this._renderer.updateSystem(this),this.neededToUpdateRender=!1),this.onlyUsedByOther||this.emit(e,this.emissionState,this.emitter.matrixWorld),this.emitterShape.update(this,e);for(let r=0;r<this.behaviors.length;r++){this.behaviors[r].frameUpdate(e);for(let i=0;i<this.particleNum;i++)this.particles[i].died||this.behaviors[r].update(this.particles[i],e)}for(let r=0;r<this.particleNum;r++)this.rendererEmitterSettings.followLocalOrigin&&this.particles[r].localPosition?(this.particles[r].position.copy(this.particles[r].localPosition),this.particles[r].parentMatrix?this.particles[r].position.applyMatrix4(this.particles[r].parentMatrix):this.particles[r].position.applyMatrix4(this.emitter.matrixWorld)):this.particles[r].position.addScaledVector(this.particles[r].velocity,e*this.particles[r].speedModifier),this.particles[r].age+=e;if(this.rendererSettings.renderMode===3)for(let r=0;r<this.particleNum;r++)this.particles[r].update();for(let r=0;r<this.particleNum;r++){let i=this.particles[r];i.died&&(!(i instanceof Ee)||i.previous.length===0)&&(this.particles[r]=this.particles[this.particleNum-1],this.particles[this.particleNum-1]=i,this.particleNum--,r--,this.fire({type:"particleDied",particleSystem:this,particle:i}))}}emit(e,t,r){t.time>this.duration&&(this.looping?(t.time-=this.duration,t.burstIndex=0,this.behaviors.forEach(s=>{s.reset()})):!this.emitEnded&&!this.onlyUsedByOther&&this.endEmit()),this.normalMatrix.getNormalMatrix(r);let i=Math.ceil(t.waitEmiting);for(this.spawn(i,t,r),t.waitEmiting-=i;t.burstIndex<this.emissionBursts.length&&this.emissionBursts[t.burstIndex].time<=t.time;){if(Math.random()<this.emissionBursts[t.burstIndex].probability){let s=this.emissionBursts[t.burstIndex].count.genValue(this.memory,this.time);t.isBursting=!0,t.burstParticleCount=s,this.spawn(s,t,r),t.isBursting=!1}t.burstIndex++}if(!this.emitEnded&&(t.waitEmiting+=e*this.emissionOverTime.genValue(this.memory,t.time/this.duration),t.previousWorldPos!=null)){this.temp.set(r.elements[12],r.elements[13],r.elements[14]),t.travelDistance+=t.previousWorldPos.distanceTo(this.temp);let s=this.emissionOverDistance.genValue(this.memory,t.time/this.duration);if(t.travelDistance*s>0){let n=Math.floor(t.travelDistance*s);t.travelDistance-=n/s,t.waitEmiting+=n}}t.previousWorldPos===void 0&&(t.previousWorldPos=new x),t.previousWorldPos.set(r.elements[12],r.elements[13],r.elements[14]),t.time+=e}toJSON(e,t={}){if((e===void 0||typeof e=="string")&&(e={geometries:{},materials:{},textures:{},images:{},shapes:{},skeletons:{},animations:{},nodes:{}}),e.materials[this.rendererSettings.material.uuid]=this.rendererSettings.material.toJSON(e),t.useUrlForImage&&this.texture?.source!==void 0){let n=this.texture.source;e.images[n.uuid]={uuid:n.uuid,url:this.texture.image.url}}let i;this.renderMode===3?i={startLength:this.rendererEmitterSettings.startLength.toJSON(),followLocalOrigin:this.rendererEmitterSettings.followLocalOrigin}:this.renderMode===2?i={}:this.renderMode===1?i={speedFactor:this.rendererEmitterSettings.speedFactor,lengthFactor:this.rendererEmitterSettings.lengthFactor}:i={};let s=this.rendererSettings.instancingGeometry;return e.geometries&&!e.geometries[s.uuid]&&(e.geometries[s.uuid]=s.toJSON()),{version:"3.0",autoDestroy:this.autoDestroy,looping:this.looping,prewarm:this.prewarm,duration:this.duration,shape:this.emitterShape.toJSON(),startLife:this.startLife.toJSON(),startSpeed:this.startSpeed.toJSON(),startRotation:this.startRotation.toJSON(),startSize:this.startSize.toJSON(),startColor:this.startColor.toJSON(),emissionOverTime:this.emissionOverTime.toJSON(),emissionOverDistance:this.emissionOverDistance.toJSON(),emissionBursts:this.emissionBursts.map(n=>({time:n.time,count:n.count.toJSON(),probability:n.probability,interval:n.interval,cycle:n.cycle})),onlyUsedByOther:this.onlyUsedByOther,instancingGeometry:this.rendererSettings.instancingGeometry.uuid,renderOrder:this.renderOrder,renderMode:this.renderMode,rendererEmitterSettings:i,material:this.rendererSettings.material.uuid,layers:this.layers.mask,startTileIndex:this.startTileIndex.toJSON(),uTileCount:this.uTileCount,vTileCount:this.vTileCount,blendTiles:this.blendTiles,softParticles:this.rendererSettings.softParticles,softFarFade:this.rendererSettings.softFarFade,softNearFade:this.rendererSettings.softNearFade,behaviors:this.behaviors.map(n=>n.toJSON()),worldSpace:this.worldSpace}}static fromJSON(e,t,r){let i=Zr(e.shape,t),s;if(e.renderMode===3){let a=e.rendererEmitterSettings;s={startLength:a.startLength!=null?v(a.startLength):new T(30),followLocalOrigin:a.followLocalOrigin}}else e.renderMode===2?s={}:e.renderMode===1?(s=e.rendererEmitterSettings,e.speedFactor!=null&&(s.speedFactor=e.speedFactor)):s={};let n=new gr;e.layers&&(n.mask=e.layers);let l=new o({autoDestroy:e.autoDestroy,looping:e.looping,prewarm:e.prewarm,duration:e.duration,shape:i,startLife:v(e.startLife),startSpeed:v(e.startSpeed),startRotation:Pe(e.startRotation),startSize:Pe(e.startSize),startColor:Ue(e.startColor),emissionOverTime:v(e.emissionOverTime),emissionOverDistance:v(e.emissionOverDistance),emissionBursts:e.emissionBursts?.map(a=>({time:a.time,count:typeof a.count=="number"?new T(a.count):v(a.count),probability:a.probability??1,interval:a.interval??.1,cycle:a.cycle??1})),onlyUsedByOther:e.onlyUsedByOther,instancingGeometry:t.geometries[e.instancingGeometry],renderMode:e.renderMode,rendererEmitterSettings:s,renderOrder:e.renderOrder,layers:n,material:e.material?t.materials[e.material]:e.texture?new si({map:t.textures[e.texture],transparent:e.transparent??!0,blending:e.blending,side:ni}):new si({color:16777215,transparent:!0,blending:$i,side:ni}),startTileIndex:typeof e.startTileIndex=="number"?new T(e.startTileIndex):v(e.startTileIndex),uTileCount:e.uTileCount,vTileCount:e.vTileCount,blendTiles:e.blendTiles,softParticles:e.softParticles,softFarFade:e.softFarFade,softNearFade:e.softNearFade,behaviors:[],worldSpace:e.worldSpace});return l.behaviors=e.behaviors.map(a=>{let m=ti(a,l);return m&&m.type==="EmitSubParticleSystem"&&(r[a.subParticleSystem]=m),m}).filter(a=>a!==null),l}addBehavior(e){this.behaviors.push(e)}getRendererSettings(){return this.rendererSettings}addEventListener(e,t){this.listeners[e]||(this.listeners[e]=[]),this.listeners[e].push(t)}removeAllEventListeners(e){this.listeners[e]&&(this.listeners[e]=[])}removeEventListener(e,t){if(this.listeners[e]){let r=this.listeners[e].indexOf(t);r!==-1&&this.listeners[e].splice(r,1)}}fire(e){this.listeners[e.type]&&this.listeners[e.type].forEach(t=>t(e))}clone(){let e=[];for(let s of this.emissionBursts){let n={};Object.assign(n,s),e.push(n)}let t=[];for(let s of this.behaviors)t.push(s.clone());let r;this.renderMode===3?r={startLength:this.rendererEmitterSettings.startLength.clone(),followLocalOrigin:this.rendererEmitterSettings.followLocalOrigin}:this.renderMode===1?r={lengthFactor:this.rendererEmitterSettings.lengthFactor,speedFactor:this.rendererEmitterSettings.speedFactor}:r={};let i=new gr;return i.mask=this.layers.mask,new o({autoDestroy:this.autoDestroy,looping:this.looping,duration:this.duration,shape:this.emitterShape.clone(),startLife:this.startLife.clone(),startSpeed:this.startSpeed.clone(),startRotation:this.startRotation.clone(),startSize:this.startSize.clone(),startColor:this.startColor.clone(),emissionOverTime:this.emissionOverTime.clone(),emissionOverDistance:this.emissionOverDistance.clone(),emissionBursts:e,onlyUsedByOther:this.onlyUsedByOther,instancingGeometry:this.rendererSettings.instancingGeometry,renderMode:this.renderMode,renderOrder:this.renderOrder,rendererEmitterSettings:r,material:this.rendererSettings.material,startTileIndex:this.startTileIndex,uTileCount:this.uTileCount,vTileCount:this.vTileCount,blendTiles:this.blendTiles,softParticles:this.softParticles,softFarFade:this.softFarFade,softNearFade:this.softNearFade,behaviors:t,worldSpace:this.worldSpace,layers:i})}};function De(o,e){let t=o.reduce((r,i)=>r+i.stride*(i.half?2:4),0);return{buffers:o,bytesPerInstance:t,...e}}var ai=De([{stride:12,half:!1,attributes:[{name:"offset",itemSize:3,offset:0},{name:"rotation",itemSize:1,offset:3},{name:"size",itemSize:3,offset:4},{name:"uvTile",itemSize:1,offset:7},{name:"color",itemSize:4,offset:8}]}],{offset:{buffer:0,offset:0},rotation:{buffer:0,offset:3},rotationSize:1,size:{buffer:0,offset:4},uvTile:{buffer:0,offset:7},color:{buffer:0,offset:8},velocity:null}),nn=De([{stride:16,half:!1,attributes:[...ai.buffers[0].attributes,{name:"velocity",itemSize:4,offset:12}]}],{offset:{buffer:0,offset:0},rotation:{buffer:0,offset:3},rotationSize:1,size:{buffer:0,offset:4},uvTile:{buffer:0,offset:7},color:{buffer:0,offset:8},velocity:{buffer:0,offset:12}}),sn=De([{stride:16,half:!1,attributes:[{name:"offset",itemSize:3,offset:0},{name:"uvTile",itemSize:1,offset:3},{name:"rotation",itemSize:4,offset:4},{name:"size",itemSize:3,offset:8},{name:"color",itemSize:4,offset:12}]}],{offset:{buffer:0,offset:0},uvTile:{buffer:0,offset:3},rotation:{buffer:0,offset:4},rotationSize:4,size:{buffer:0,offset:8},color:{buffer:0,offset:12},velocity:null}),vr=De([{stride:5,half:!1,attributes:[{name:"offset",itemSize:3,offset:0},{name:"rotation",itemSize:1,offset:3},{name:"uvTile",itemSize:1,offset:4}]},{stride:8,half:!0,attributes:[{name:"color",itemSize:4,offset:0},{name:"size",itemSize:4,offset:4}]}],{offset:{buffer:0,offset:0},rotation:{buffer:0,offset:3},rotationSize:1,uvTile:{buffer:0,offset:4},color:{buffer:1,offset:0},size:{buffer:1,offset:4},velocity:null}),on=De([vr.buffers[0],{stride:12,half:!0,attributes:[...vr.buffers[1].attributes,{name:"velocity",itemSize:4,offset:8}]}],{offset:{buffer:0,offset:0},rotation:{buffer:0,offset:3},rotationSize:1,uvTile:{buffer:0,offset:4},color:{buffer:1,offset:0},size:{buffer:1,offset:4},velocity:{buffer:1,offset:8}}),an=De([{stride:4,half:!1,attributes:[{name:"offset",itemSize:3,offset:0},{name:"uvTile",itemSize:1,offset:3}]},{stride:12,half:!0,attributes:[{name:"rotation",itemSize:4,offset:0},{name:"color",itemSize:4,offset:4},{name:"size",itemSize:4,offset:8}]}],{offset:{buffer:0,offset:0},uvTile:{buffer:0,offset:3},rotation:{buffer:1,offset:0},rotationSize:4,color:{buffer:1,offset:4},size:{buffer:1,offset:8},velocity:null});function ln(){return typeof globalThis.Float16Array=="function"}function Mr(o,e={}){let t=e.halfFloat===!0&&ln();switch(o){case 2:return t?an:sn;case 1:return t?on:nn;case 0:case 4:case 5:return t?vr:ai;default:throw new Error("render mode unavailable")}}var wr={stride:17,position:0,previous:3,next:6,side:9,width:10,uv:11,color:13,attributes:[{name:"position",itemSize:3,offset:0},{name:"previous",itemSize:3,offset:3},{name:"next",itemSize:3,offset:6},{name:"side",itemSize:1,offset:9},{name:"width",itemSize:1,offset:10},{name:"uv",itemSize:2,offset:11},{name:"color",itemSize:4,offset:13}]},td={stride:12,position:0,width:3,color:4,u:8,v0:9,v1:10,flags:11};import{DynamicDrawUsage as mn,InstancedBufferGeometry as hn,InstancedInterleavedBuffer as un,InterleavedBufferAttribute as cn}from "/vendor/three.module.js";var Yt=class extends Le{constructor(t){super(t);this.instanceBuffers=[];this.scratch_=null;this.repack_=null;this.vector_=new x;this.vector2_=new x;this.vector3_=new x;this.quaternion_=new V;this.quaternion2_=new V;this.quaternion3_=new V;this.rotationMat_=new se;this.rotationMat2_=new se;this.maxParticles=1e3,this.layout=Mr(t.renderMode)}get instanceBuffer(){return this.instanceBuffers[0]}get fullLayout(){return Mr(this.settings.renderMode)}buildExpandableBuffers(){this.instanceBuffers=this.layout.buffers.map(r=>{let i=this.maxParticles*r.stride,s=r.half?new globalThis.Float16Array(i):new Float32Array(i),n=new un(s,r.stride,1);n.setUsage(mn);for(let l of r.attributes)this.geometry.setAttribute(l.name,new cn(n,l.itemSize,l.offset));return n});let t=this.fullLayout;if(this.layout!==t){this.scratch_=new Float32Array(this.maxParticles*t.buffers[0].stride);let r=t.buffers[0].attributes,i=[];this.layout.buffers.forEach((s,n)=>{for(let l of s.attributes){let a=r.find(m=>m.name===l.name);i.push(n,l.offset,a.offset,Math.min(l.itemSize,a.itemSize))}}),this.repack_=new Int32Array(i)}else this.scratch_=null,this.repack_=null}setupBuffers(){this.geometry&&this.geometry.dispose(),this.geometry=new hn,this.geometry.instanceCount=0,this.geometry.setIndex(this.settings.instancingGeometry.getIndex()),this.settings.instancingGeometry.hasAttribute("normal")&&this.geometry.setAttribute("normal",this.settings.instancingGeometry.getAttribute("normal")),this.geometry.setAttribute("position",this.settings.instancingGeometry.getAttribute("position")),this.settings.instancingGeometry.hasAttribute("uv")&&this.geometry.setAttribute("uv",this.settings.instancingGeometry.getAttribute("uv")),this.buildExpandableBuffers()}expandBuffers(t){for(;t>=this.maxParticles;)this.maxParticles*=2;this.setupBuffers()}update(){let t=this.collectVisibleSystems(),r=0;for(let p=0;p<t.length;p++)r+=t[p].particleNum;r>this.maxParticles&&this.expandBuffers(r);let i=this.fullLayout,s=i.buffers[0].stride,n=i.offset.offset,l=i.rotation.offset,a=i.size.offset,m=i.uvTile.offset,h=i.color.offset,u=i.velocity?i.velocity.offset:-1,f=this.settings.renderMode===2,c=this.scratch_??this.instanceBuffers[0].array,d=0;for(let p=0;p<t.length;p++){let y=t[p],b=y.emitter;b.updateMatrixWorld&&(b.updateWorldMatrix(!0,!1),b.updateMatrixWorld(!0));let w=y.particles,P=y.particleNum,O=this.quaternion2_,S=this.vector2_,M=this.vector3_;y.emitter.matrixWorld.decompose(S,O,M),this.rotationMat_.setFromMatrix4(y.emitter.matrixWorld);let g=y.worldSpace,E=y.emitter.matrixWorld.elements,A=Math.abs(M.x),N=Math.abs(M.y),G=Math.abs(M.z),B=0,W=0;u>=0&&(B=y.rendererEmitterSettings.speedFactor,B===0&&(B=.001),W=y.rendererEmitterSettings.lengthFactor);for(let X=0;X<P;X++,d++){let F=w[X],z=d*s;if(f){let _;if(g)_=F.rotation;else{let I;F.parentMatrix?I=this.quaternion3_.setFromRotationMatrix(F.parentMatrix):I=O,_=this.quaternion_,_.copy(I).multiply(F.rotation)}c[z+l]=_.x,c[z+l+1]=_.y,c[z+l+2]=_.z,c[z+l+3]=_.w}else c[z+l]=F.rotation;let C=F.position,J=F.size;if(g)c[z+n]=C.x,c[z+n+1]=C.y,c[z+n+2]=C.z,c[z+a]=J.x,c[z+a+1]=J.y,c[z+a+2]=J.z;else{let _=F.parentMatrix?F.parentMatrix.elements:E,I=C.x,K=C.y,H=C.z,k=1/(_[3]*I+_[7]*K+_[11]*H+_[15]);c[z+n]=(_[0]*I+_[4]*K+_[8]*H+_[12])*k,c[z+n+1]=(_[1]*I+_[5]*K+_[9]*H+_[13])*k,c[z+n+2]=(_[2]*I+_[6]*K+_[10]*H+_[14])*k,F.parentMatrix?(c[z+a]=J.x,c[z+a+1]=J.y,c[z+a+2]=J.z):(c[z+a]=J.x*A,c[z+a+1]=J.y*N,c[z+a+2]=J.z*G)}let D=F.color;if(c[z+h]=D.x,c[z+h+1]=D.y,c[z+h+2]=D.z,c[z+h+3]=D.w,c[z+m]=F.uvTile,u>=0){let _;g?_=F.velocity:(_=this.vector_,F.parentMatrix?(this.rotationMat2_.setFromMatrix4(F.parentMatrix),_.copy(F.velocity).applyMatrix3(this.rotationMat2_)):_.copy(F.velocity).applyMatrix3(this.rotationMat_)),c[z+u]=_.x*B,c[z+u+1]=_.y*B,c[z+u+2]=_.z*B,c[z+u+3]=W}}}if(this.geometry.instanceCount=d,this.repack_!==null&&this.repack(d,s),d>0)for(let p=0;p<this.instanceBuffers.length;p++){let y=this.instanceBuffers[p];y.clearUpdateRanges(),y.addUpdateRange(0,d*this.layout.buffers[p].stride),y.needsUpdate=!0}}repack(t,r){let i=this.scratch_,s=this.repack_,n=this.layout.buffers;for(let l=0;l<s.length;l+=4){let a=s[l],m=this.instanceBuffers[a].array,h=n[a].stride,u=s[l+1],f=s[l+2],c=s[l+3];for(let d=0;d<t;d++){let p=d*h+u,y=d*r+f;for(let b=0;b<c;b++)m[p+b]=i[y+b]}}}dispose(){this.geometry.dispose()}};import{BufferAttribute as dn,BufferGeometry as fn,DynamicDrawUsage as li,InterleavedBuffer as pn,InterleavedBufferAttribute as yn}from "/vendor/three.module.js";var Zt=class extends Le{constructor(t){super(t);this.vector_=new x;this.vector2_=new x;this.vector3_=new x;this.quaternion_=new V;this.maxParticles=1e4}setupBuffers(){this.geometry&&this.geometry.dispose(),this.geometry=new fn,this.geometry.setDrawRange(0,0);let t=this.maxParticles*2,r=t<=65536?new Uint16Array(this.maxParticles*6):new Uint32Array(this.maxParticles*6);this.indexBuffer=new dn(r,1),this.indexBuffer.setUsage(li),this.geometry.setIndex(this.indexBuffer);let i=wr;this.vertexBuffer=new pn(new Float32Array(t*i.stride),i.stride),this.vertexBuffer.setUsage(li);for(let s of i.attributes)this.geometry.setAttribute(s.name,new yn(this.vertexBuffer,s.itemSize,s.offset))}expandBuffers(t){for(;t>=this.maxParticles;)this.maxParticles*=2;this.setupBuffers()}update(){let t=0,r=0,i=0,s=this.collectVisibleSystems();for(let S=0;S<s.length;S++){let M=s[S];for(let g=0;g<M.particleNum;g++)i+=M.particles[g].previous.length*2}i>this.maxParticles&&this.expandBuffers(i);let n=wr,l=n.stride,a=n.position,m=n.previous,h=n.next,u=n.side,f=n.width,c=n.uv,d=n.color,p=this.vertexBuffer.array,y=this.indexBuffer.array,b=this.settings.uTileCount,w=this.settings.vTileCount,P=1/b,O=1/w;for(let S=0;S<s.length;S++){let M=s[S],g=M.emitter;g.updateMatrixWorld&&(g.updateWorldMatrix(!0,!1),g.updateMatrixWorld(!0));let E=this.quaternion_,A=this.vector2_,N=this.vector3_;M.emitter.matrixWorld.decompose(A,E,N);let G=(Math.abs(N.x)+Math.abs(N.y)+Math.abs(N.z))/3,B=M.worldSpace,W=M.emitter.matrixWorld.elements,X=M.particles,F=M.particleNum;for(let z=0;z<F;z++){let C=X[z],J=C.uvTile%w,D=Math.floor(C.uvTile/w+.001),_=B?null:C.parentMatrix?C.parentMatrix.elements:W,I=B||C.parentMatrix?1:G,K=C.previous.length,H=C.previous.values(),k=H.next(),ie=k.value,$=ie;k.done||(k=H.next());let R;k.value!==void 0?R=k.value:R=$;for(let ge=0;ge<K;ge++,t+=2){let j=t*l,te=j+l;Vr(p,j+a,te+a,$.position,_),Vr(p,j+m,te+m,ie.position,_),Vr(p,j+h,te+h,R.position,_),p[j+u]=1,p[te+u]=-1;let Ge=$.size*I;p[j+f]=Ge,p[te+f]=Ge;let Ce=(ge/K+J)*P;p[j+c]=Ce,p[j+c+1]=(w-D-1)*O,p[te+c]=Ce,p[te+c+1]=(w-D)*O;let oe=$.color;if(p[j+d]=oe.x,p[j+d+1]=oe.y,p[j+d+2]=oe.z,p[j+d+3]=oe.w,p[te+d]=oe.x,p[te+d+1]=oe.y,p[te+d+2]=oe.z,p[te+d+3]=oe.w,ge+1<K){let he=r*3;y[he]=t,y[he+1]=t+1,y[he+2]=t+2,y[he+3]=t+2,y[he+4]=t+1,y[he+5]=t+3,r+=2}ie=$,$=R,k.done||(k=H.next(),k.value!==void 0&&(R=k.value))}}}this.vertexBuffer.clearUpdateRanges(),this.vertexBuffer.addUpdateRange(0,t*l),this.vertexBuffer.needsUpdate=!0,this.indexBuffer.clearUpdateRanges(),this.indexBuffer.addUpdateRange(0,r*3),this.indexBuffer.needsUpdate=!0,this.geometry.setDrawRange(0,r*3)}dispose(){this.geometry.dispose()}};function Vr(o,e,t,r,i){let s=r.x,n=r.y,l=r.z;if(i!==null){let a=1/(i[3]*s+i[7]*n+i[11]*l+i[15]),m=(i[0]*s+i[4]*n+i[8]*l+i[12])*a,h=(i[1]*s+i[5]*n+i[9]*l+i[13])*a,u=(i[2]*s+i[6]*n+i[10]*l+i[14])*a;s=m,n=h,l=u}o[e]=s,o[e+1]=n,o[e+2]=l,o[t]=s,o[t+1]=n,o[t+2]=l}import{Uniform as be,ShaderMaterial as ci}from "/vendor/three.module.js";var Tt=`

#include <common>
#include <color_pars_fragment>
#include <map_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
#include <alphatest_pars_fragment>

#include <tile_pars_fragment>
#include <soft_pars_fragment>

void main() {

    #include <clipping_planes_fragment>
    
    vec3 outgoingLight = vec3( 0.0 );
    vec4 diffuseColor = vColor;
    
    #include <logdepthbuf_fragment>
    
    #include <tile_fragment>
    #include <alphatest_fragment>

    outgoingLight = diffuseColor.rgb;
    
    #ifdef USE_COLOR_AS_ALPHA
    gl_FragColor = vec4( outgoingLight, diffuseColor.r );
    #else
    gl_FragColor = vec4( outgoingLight, diffuseColor.a );
    #endif
    
    #include <soft_fragment>
    #include <tonemapping_fragment>
}
`;var mi=`
#include <common>
#include <color_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>

#include <tile_pars_vertex>
#include <soft_pars_vertex>

attribute vec3 offset;
attribute float rotation;
attribute vec3 size;

void main() {
	
    vec2 alignedPosition = position.xy * size.xy;
    
    vec2 rotatedPosition;
    rotatedPosition.x = cos( rotation ) * alignedPosition.x - sin( rotation ) * alignedPosition.y;
    rotatedPosition.y = sin( rotation ) * alignedPosition.x + cos( rotation ) * alignedPosition.y;
#ifdef HORIZONTAL
    vec4 mvPosition = modelMatrix * vec4( offset, 1.0 );
    mvPosition.x += rotatedPosition.x;
    mvPosition.z -= rotatedPosition.y;
    mvPosition = viewMatrix * mvPosition;
#elif defined(VERTICAL)
    vec4 mvPosition = modelMatrix * vec4( offset, 1.0 );
    mvPosition.y += rotatedPosition.y;
    mvPosition = viewMatrix * mvPosition;
    mvPosition.x += rotatedPosition.x;
#else
    vec4 mvPosition = modelViewMatrix * vec4( offset, 1.0 );
    mvPosition.xy += rotatedPosition;
#endif

	vColor = color;

	gl_Position = projectionMatrix * mvPosition;

	#include <logdepthbuf_vertex>

	#include <clipping_planes_vertex>

	#include <tile_vertex>
	#include <soft_vertex>
}
`;var hi=`
#include <common>
#include <color_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
#include <tile_pars_vertex>
#include <soft_pars_vertex>

attribute vec3 offset;
attribute vec4 rotation;
attribute vec3 size;
// attribute vec4 color;

void main() {

    float x2 = rotation.x + rotation.x, y2 = rotation.y + rotation.y, z2 = rotation.z + rotation.z;
    float xx = rotation.x * x2, xy = rotation.x * y2, xz = rotation.x * z2;
    float yy = rotation.y * y2, yz = rotation.y * z2, zz = rotation.z * z2;
    float wx = rotation.w * x2, wy = rotation.w * y2, wz = rotation.w * z2;
    float sx = size.x, sy = size.y, sz = size.z;
    
    mat4 matrix = mat4(( 1.0 - ( yy + zz ) ) * sx, ( xy + wz ) * sx, ( xz - wy ) * sx, 0.0,  // 1. column
                      ( xy - wz ) * sy, ( 1.0 - ( xx + zz ) ) * sy, ( yz + wx ) * sy, 0.0,  // 2. column
                      ( xz + wy ) * sz, ( yz - wx ) * sz, ( 1.0 - ( xx + yy ) ) * sz, 0.0,  // 3. column
                      offset.x, offset.y, offset.z, 1.0);
    
    vec4 mvPosition = modelViewMatrix * (matrix * vec4( position, 1.0 ));

	vColor = color;

	gl_Position = projectionMatrix * mvPosition;

	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
    #include <tile_vertex>
    #include <soft_vertex>
}
`;var Et=`
#define STANDARD
varying vec3 vViewPosition;
#ifdef USE_TRANSMISSION
	varying vec3 vWorldPosition;
#endif
#include <common>

attribute vec3 offset;
attribute vec4 rotation;
attribute vec3 size;
#include <tile_pars_vertex>
#include <displacementmap_pars_vertex>
#include <color_pars_vertex>
#include <fog_pars_vertex>
#include <normal_pars_vertex>
#include <morphtarget_pars_vertex>
#include <skinning_pars_vertex>
#include <shadowmap_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>

void main() {

    #include <tile_vertex>
    float x2 = rotation.x + rotation.x, y2 = rotation.y + rotation.y, z2 = rotation.z + rotation.z;
    float xx = rotation.x * x2, xy = rotation.x * y2, xz = rotation.x * z2;
    float yy = rotation.y * y2, yz = rotation.y * z2, zz = rotation.z * z2;
    float wx = rotation.w * x2, wy = rotation.w * y2, wz = rotation.w * z2;
    float sx = size.x, sy = size.y, sz = size.z;

    mat4 particleMatrix = mat4(( 1.0 - ( yy + zz ) ) * sx, ( xy + wz ) * sx, ( xz - wy ) * sx, 0.0,  // 1. column
                      ( xy - wz ) * sy, ( 1.0 - ( xx + zz ) ) * sy, ( yz + wx ) * sy, 0.0,  // 2. column
                      ( xz + wy ) * sz, ( yz - wx ) * sz, ( 1.0 - ( xx + yy ) ) * sz, 0.0,  // 3. column
                      offset.x, offset.y, offset.z, 1.0);

#include <color_vertex>
#include <morphinstance_vertex>
#include <morphcolor_vertex>
#include <batching_vertex>

#include <beginnormal_vertex>
#include <morphnormal_vertex>
#include <skinbase_vertex>
#include <skinnormal_vertex>

	// replace defaultnormal_vertex
	vec3 transformedNormal = objectNormal;
    mat3 m = mat3( particleMatrix );
    transformedNormal /= vec3( dot( m[ 0 ], m[ 0 ] ), dot( m[ 1 ], m[ 1 ] ), dot( m[ 2 ], m[ 2 ] ) );
    transformedNormal = m * transformedNormal;
    transformedNormal = normalMatrix * transformedNormal;
    #ifdef FLIP_SIDED
        transformedNormal = - transformedNormal;
    #endif
    #ifdef USE_TANGENT
        vec3 transformedTangent = ( modelViewMatrix * vec4( objectTangent, 0.0 ) ).xyz;
        #ifdef FLIP_SIDED
        transformedTangent = - transformedTangent;
        #endif
    #endif

	#include <normal_vertex>
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <skinning_vertex>
	#include <displacementmap_vertex>

	// replace include <project_vertex>
  vec4 mvPosition = vec4( transformed, 1.0 );
  mvPosition = modelViewMatrix * (particleMatrix * mvPosition);
	gl_Position = projectionMatrix * mvPosition;

	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
	
	vViewPosition = - mvPosition.xyz;
	
	#include <worldpos_vertex>
	#include <shadowmap_vertex>
	#include <fog_vertex>
#ifdef USE_TRANSMISSION
    vWorldPosition = worldPosition.xyz;
#endif
}
`;var ui=`
#include <common>
#include <color_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>

#include <tile_pars_vertex>
#include <soft_pars_vertex>

attribute vec3 offset;
attribute float rotation;
attribute vec3 size;
attribute vec4 velocity;

uniform float speedFactor;

void main() {
    float lengthFactor = velocity.w;
    float avgSize = (size.x + size.y) * 0.5;
#ifdef USE_SKEW
    vec4 mvPosition = modelViewMatrix * vec4( offset, 1.0 );
    vec3 viewVelocity = normalMatrix * velocity.xyz;

    vec3 scaledPos = vec3(position.xy * size.xy, position.z);
    float vlength = length(viewVelocity);
    vec3 projVelocity =  dot(scaledPos, viewVelocity) * viewVelocity / vlength;
    mvPosition.xyz += scaledPos + projVelocity * (speedFactor / avgSize + lengthFactor / vlength);
#else
    vec4 mvPosition = modelViewMatrix * vec4( offset, 1.0 );
    vec3 viewVelocity = normalMatrix * velocity.xyz;
    float vlength = length(viewVelocity); 
    mvPosition.xyz += position.y * normalize(cross(mvPosition.xyz, viewVelocity)) * avgSize; // switch the cross to  match unity implementation
    mvPosition.xyz -= (position.x + 0.5) * viewVelocity * (1.0 + lengthFactor / vlength) * avgSize; // minus position.x to match unity implementation
#endif
	vColor = color;
	gl_Position = projectionMatrix * mvPosition;
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
	#include <tile_vertex>
	#include <soft_vertex>
}
`;function Nt(o){return o===0?"uv":`uv${o}`}import{MeshPhysicalMaterial as xn,MeshStandardMaterial as bn}from "/vendor/three.module.js";var Wt=class extends bn{constructor(e){super(e)}onBeforeCompile(e,t){super.onBeforeCompile(e,t),e.vertexShader=Et}},Kt=class extends xn{constructor(e){super(e)}onBeforeCompile(e,t){super.onBeforeCompile(e,t),e.vertexShader=Et}};var $t=class extends Yt{constructor(e){super(e),this.setupBuffers(),this.rebuildMaterial()}rebuildMaterial(){this.layers.mask=this.settings.layers.mask;let e={},t={};this.settings.material.type!=="MeshStandardMaterial"&&this.settings.material.type!=="MeshPhysicalMaterial"&&(e.map=new be(this.settings.material.map)),this.settings.material.alphaTest&&(t.USE_ALPHATEST="",e.alphaTest=new be(this.settings.material.alphaTest)),t.USE_UV="";let r=this.settings.uTileCount,i=this.settings.vTileCount;(r>1||i>1)&&(t.UV_TILE="",e.tileCount=new be(new ue(r,i))),this.settings.material.defines&&this.settings.material.defines.USE_COLOR_AS_ALPHA!==void 0&&(t.USE_COLOR_AS_ALPHA=""),this.settings.material.normalMap&&(t.USE_NORMALMAP="",t.NORMALMAP_UV=Nt(this.settings.material.normalMap.channel),e.normalMapTransform=new be(new se().copy(this.settings.material.normalMap.matrix))),this.settings.material.map&&(t.USE_MAP="",this.settings.blendTiles&&(t.TILE_BLEND=""),t.MAP_UV=Nt(this.settings.material.map.channel),e.mapTransform=new be(new se().copy(this.settings.material.map.matrix))),t.USE_COLOR_ALPHA="";let s;if(this.settings.softParticles){t.SOFT_PARTICLES="";let l=this.settings.softNearFade,a=1/(this.settings.softFarFade-this.settings.softNearFade);e.softParams=new be(new ue(l,a)),e.depthTexture=new be(null);let m=e.projParams=new be(new q);s=(h,u,f)=>{m.value.set(f.near,f.far,0,0)}}let n=!1;if(this.settings.renderMode===0||this.settings.renderMode===5||this.settings.renderMode===4||this.settings.renderMode===2){let l,a;this.settings.renderMode===2?this.settings.material.type==="MeshStandardMaterial"||this.settings.material.type==="MeshPhysicalMaterial"?(t.USE_COLOR="",l=Et,a=Tt,n=!0):(l=hi,a=Tt):(l=mi,a=Tt),this.settings.renderMode===5?t.VERTICAL="":this.settings.renderMode===4&&(t.HORIZONTAL="");let m=!1;this.settings.renderMode===2&&(this.settings.material.type==="MeshStandardMaterial"?(this.material=new Wt({}),this.material.copy(this.settings.material),this.material.uniforms=e,this.material.defines=t,m=!0):this.settings.material.type==="MeshPhysicalMaterial"&&(this.material=new Kt({}),this.material.copy(this.settings.material),this.material.uniforms=e,this.material.defines=t,m=!0)),m||(this.material=new ci({uniforms:e,defines:t,vertexShader:l,fragmentShader:a,transparent:this.settings.material.transparent,depthWrite:!this.settings.material.transparent,blending:this.settings.material.blending,blendDst:this.settings.material.blendDst,blendSrc:this.settings.material.blendSrc,blendEquation:this.settings.material.blendEquation,premultipliedAlpha:this.settings.material.premultipliedAlpha,side:this.settings.material.side,alphaTest:this.settings.material.alphaTest,depthTest:this.settings.material.depthTest,lights:n}))}else if(this.settings.renderMode===1)e.speedFactor=new be(1),this.material=new ci({uniforms:e,defines:t,vertexShader:ui,fragmentShader:Tt,transparent:this.settings.material.transparent,depthWrite:!this.settings.material.transparent,blending:this.settings.material.blending,blendDst:this.settings.material.blendDst,blendSrc:this.settings.material.blendSrc,blendEquation:this.settings.material.blendEquation,premultipliedAlpha:this.settings.material.premultipliedAlpha,side:this.settings.material.side,alphaTest:this.settings.material.alphaTest,depthTest:this.settings.material.depthTest});else throw new Error("render mode unavailable");this.material&&s&&(this.material.onBeforeRender=s)}};import{AdditiveBlending as gn,ShaderMaterial as Sn,Uniform as pi}from "/vendor/three.module.js";var di=`

#include <common>
#include <tile_pars_fragment>
#include <map_pars_fragment>
#include <fog_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>

uniform sampler2D alphaMap;
uniform float useAlphaMap;
uniform float visibility;
uniform float alphaTest;

varying vec4 vColor;
    
void main() {
    #include <clipping_planes_fragment>
    #include <logdepthbuf_fragment>

    vec4 diffuseColor = vColor;
    
    #ifdef USE_MAP
    #include <tile_fragment>
    #ifndef USE_COLOR_AS_ALPHA
    #endif
    #endif
    if( useAlphaMap == 1. ) diffuseColor.a *= texture2D( alphaMap, vUv).a;
    if( diffuseColor.a < alphaTest ) discard;
    gl_FragColor = diffuseColor;

    #include <fog_fragment>
    #include <tonemapping_fragment>
}`;var fi=`
#include <common>
#include <tile_pars_vertex>
#include <color_pars_vertex>
#include <clipping_planes_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <fog_pars_vertex>

attribute vec3 previous;
attribute vec3 next;
attribute float side;
attribute float width;

uniform vec2 resolution;
uniform float lineWidth;
uniform float sizeAttenuation;
    
vec2 fix(vec4 i, float aspect) {
    vec2 res = i.xy / i.w;
    res.x *= aspect;
    return res;
}
    
void main() {

    #include <tile_vertex>
    
    float aspect = resolution.x / resolution.y;

    vColor = color;

    mat4 m = projectionMatrix * modelViewMatrix;
    vec4 finalPosition = m * vec4( position, 1.0 );
    vec4 prevPos = m * vec4( previous, 1.0 );
    vec4 nextPos = m * vec4( next, 1.0 );

    vec2 currentP = fix( finalPosition, aspect );
    vec2 prevP = fix( prevPos, aspect );
    vec2 nextP = fix( nextPos, aspect );

    float w = lineWidth * width;

    vec2 dir;
    if( nextP == currentP ) dir = normalize( currentP - prevP );
    else if( prevP == currentP ) dir = normalize( nextP - currentP );
    else {
        vec2 dir1 = normalize( currentP - prevP );
        vec2 dir2 = normalize( nextP - currentP );
        dir = normalize( dir1 + dir2 );

        vec2 perp = vec2( -dir1.y, dir1.x );
        vec2 miter = vec2( -dir.y, dir.x );
        //w = clamp( w / dot( miter, perp ), 0., 4., * lineWidth * width );

    }

    //vec2 normal = ( cross( vec3( dir, 0. ) vec3( 0., 0., 1. ) ) ).xy;
    vec4 normal = vec4( -dir.y, dir.x, 0., 1. );
    normal.xy *= .5 * w;
    normal *= projectionMatrix;
    if( sizeAttenuation == 0. ) {
        normal.xy *= finalPosition.w;
        normal.xy /= ( vec4( resolution, 0., 1. ) * projectionMatrix ).xy;
    }

    finalPosition.xy += normal.xy * side;

    gl_Position = finalPosition;

    vec4 mvPosition = modelViewMatrix * vec4( position, 1.0 );

	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
	#include <fog_vertex>
}`;var jt=class extends Zt{constructor(e){super(e),this.setupBuffers(),this.rebuildMaterial()}rebuildMaterial(){this.layers.mask=this.settings.layers.mask;let e={lineWidth:{value:1},map:{value:null},useMap:{value:0},alphaMap:{value:null},useAlphaMap:{value:0},resolution:{value:new ue(1,1)},sizeAttenuation:{value:1},visibility:{value:1},alphaTest:{value:0}},t={};if(t.USE_UV="",t.USE_COLOR_ALPHA="",this.settings.material.map&&(t.USE_MAP="",t.MAP_UV=Nt(this.settings.material.map.channel),e.map=new pi(this.settings.material.map),e.mapTransform=new pi(new se().copy(this.settings.material.map.matrix))),this.settings.material.defines&&this.settings.material.defines.USE_COLOR_AS_ALPHA!==void 0&&(t.USE_COLOR_AS_ALPHA=""),this.settings.renderMode===3)this.material=new Sn({uniforms:e,defines:t,vertexShader:fi,fragmentShader:di,transparent:this.settings.material.transparent,depthWrite:!this.settings.material.transparent,side:this.settings.material.side,blending:this.settings.material.blending||gn,blendDst:this.settings.material.blendDst,blendSrc:this.settings.material.blendSrc,blendEquation:this.settings.material.blendEquation,premultipliedAlpha:this.settings.material.premultipliedAlpha});else throw new Error("render mode unavailable")}};import{Object3D as vn}from "/vendor/three.module.js";var er=class o extends vn{constructor(){super();this.batches=[];this.systemToBatchIndex=new Map;this.type="BatchedRenderer";this.depthTexture=null}static equals(t,r){return t.material.side===r.material.side&&t.material.blending===r.material.blending&&t.material.blendSrc===r.material.blendSrc&&t.material.blendDst===r.material.blendDst&&t.material.blendEquation===r.material.blendEquation&&t.material.premultipliedAlpha===r.material.premultipliedAlpha&&t.material.transparent===r.material.transparent&&t.material.depthTest===r.material.depthTest&&t.material.type===r.material.type&&t.material.alphaTest===r.material.alphaTest&&t.material.map===r.material.map&&t.renderMode===r.renderMode&&t.blendTiles===r.blendTiles&&t.softParticles===r.softParticles&&t.softFarFade===r.softFarFade&&t.softNearFade===r.softNearFade&&t.uTileCount===r.uTileCount&&t.vTileCount===r.vTileCount&&t.instancingGeometry===r.instancingGeometry&&t.renderOrder===r.renderOrder&&t.layers.mask===r.layers.mask}addSystem(t){t._renderer=this;let r=t.getRendererSettings();for(let s=0;s<this.batches.length;s++)if(o.equals(this.batches[s].settings,r)){this.batches[s].addSystem(t),this.systemToBatchIndex.set(t,s);return}let i=this.createBatch(r);this.depthTexture&&i.applyDepthTexture(this.depthTexture),i.addSystem(t),this.batches.push(i),this.systemToBatchIndex.set(t,this.batches.length-1),this.add(i)}deleteSystem(t){let r=this.systemToBatchIndex.get(t);r!=null&&(this.batches[r].removeSystem(t),this.systemToBatchIndex.delete(t))}setDepthTexture(t){this.depthTexture=t;for(let r of this.batches)r.applyDepthTexture(t)}updateSystem(t){this.deleteSystem(t),this.addSystem(t)}update(t){this.systemToBatchIndex.forEach((r,i)=>{i.update(t)});for(let r=0;r<this.batches.length;r++)this.batches[r].update()}};var tr=class extends er{constructor(){super()}createBatch(e){switch(e.renderMode){case 3:return new jt(e);case 2:case 0:case 5:case 4:case 1:return new $t(e)}throw new Error("render mode unavailable")}};var Sf=tr;import{Sprite as On,Group as zn,Object3D as Pn,ObjectLoader as Tn,Scene as En,Color as Nn,Fog as Fn,FogExp2 as An,PerspectiveCamera as Gn,OrthographicCamera as Cn,AmbientLight as Bn,DirectionalLight as Rn,PointLight as Un,RectAreaLight as Jn,HemisphereLight as In,LightProbe as kn,SphericalHarmonics3 as Ln,SpotLight as Dn,SkinnedMesh as qn,Mesh as Qn,InstancedMesh as Xn,InstancedBufferAttribute as yi,LOD as Hn,Line as Yn,LineSegments as Zn,LineLoop as Wn,Points as Kn,Bone as $n,BatchedMesh as jn,Sphere as es,Box3 as ts}from "/vendor/three.module.js";import{Group as Mn,Clock as wn,AnimationMixer as Vn,LoopOnce as _n}from "/vendor/three.module.js";var rr=class o extends Mn{constructor(){super();this.type="QuarksPrefab";this.animationData=[];this.isPlaying=!1;this.currentTime=-1e-5;this.timeScale=1;this.duration=0;this._mixers=new Map;this._tempAnimationJSON=[];this._clock=new wn(!0)}registerBatchedRenderer(t){this._batchedRenderer=t}getOrCreateMixer(t){if(!this._mixers.has(t)){let r=new Vn(t);this._mixers.set(t,r)}return this._mixers.get(t)}addThreeAnimation(t,r,i=0,s=r.duration,n=!1){let l=this.getOrCreateMixer(t),a=l.clipAction(r);n||(a.setLoop(_n,1),a.clampWhenFinished=!0);let m={startTime:i,duration:s,type:"three",loop:n,target:t,clip:r,mixer:l,action:a};return this.animationData.push(m),this.updateDuration(),m}addParticleSystemAnimation(t,r=0,i=0,s=!1){i<=0&&(i=t.system.duration);let n={startTime:r,duration:i,type:"ps",loop:s,target:t};return this.animationData.push(n),this.pause(),this.updateDuration(),n}removeAnimation(t){this.animationData.splice(t,1),this.updateDuration()}play(){this.isPlaying||(this.isPlaying=!0)}pause(){this.isPlaying&&(this.isPlaying=!1,this.animationData.forEach(t=>{t.target&&(t.type==="ps"&&!t.target.system.paused?t.target.system.pause():t.type==="three"&&t.action&&t.action.isRunning()&&(t.action.paused=!0))}))}stop(){this.pause(),this.currentTime=-1e-5,this.animationData.forEach(t=>{t.type==="ps"&&t.target?t.target.system.stop():t.type==="three"&&t.mixer&&t.action&&t.action.reset()})}update(t){if(!this.isPlaying)return;let r=t!==void 0?t:this._clock.getDelta();this.currentTime+=r*this.timeScale,this.currentTime>this.duration&&this.stop();let i=new Set;this.animationData.forEach(s=>{let{startTime:n,duration:l,type:a,loop:m,target:h,action:u,mixer:f}=s,c=n+l,d=this.currentTime>=n,p=this.currentTime>c,y=Math.abs(this.currentTime-n)<r;if(a==="three"&&u&&f)if(d&&!p){y?(u.reset(),u.play()):u.paused&&(u.paused=!1,u.play());let w=(this.currentTime-n)%l;i.add(f)}else p&&(u.paused=!0);else a==="ps"&&h&&(d&&!p?y&&s.target.system.restart():p&&s.target.system.endEmit())}),i.forEach(s=>{s.update(r)})}setTime(t){let r=this.currentTime;this.currentTime=t,this.animationData.forEach(i=>{let{startTime:s,duration:n,type:l,target:a,action:m,mixer:h}=i;if(l==="three"&&m&&h){if(m.reset(),t>=s&&t<s+n){let u=t-s;m.time=u,m.play(),h.update(0),m.paused=!this.isPlaying}}else l==="ps"&&a&&(t>=s&&t<s+n?(r<s||r>=s+n)&&a.system.restart():a.system.endEmit())})}getDuration(){return this.duration}updateDuration(){let t=0;this.animationData.forEach(r=>{let i=r.startTime+r.duration;i>t&&(t=i)}),this.duration=t}resolveReferences(t){this._tempAnimationJSON.forEach(r=>{let i;if(t.traverse(s=>{s.uuid===r.targetUUID&&(i=s)}),i)if(r.type==="three"&&r.clipUUID){let s;i.animations&&(s=i.animations.find(n=>n.uuid===r.clipUUID)),s&&this.addThreeAnimation(i,s,r.startTime,r.duration,r.loop)}else r.type==="ps"&&this.addParticleSystemAnimation(i,r.startTime,r.duration,r.loop)}),this.updateDuration(),this._tempAnimationJSON=[]}toJSON(){let t=super.toJSON();return t.object.animationData=this.animationData.map(r=>({startTime:r.startTime,duration:r.duration,type:r.type,targetUUID:r.target.uuid,clipUUID:r.clip?.uuid,loop:r.loop})),t}static fromJSON(t){let r=new o;return t.animationData&&(r._tempAnimationJSON=t.animationData),r}};var xi=class extends Tn{constructor(e){super(e)}linkReference(e){let t={};e.traverse(function(r){t[r.uuid]=r}),e.traverse(function(r){if(r.type==="ParticleEmitter"){let i=r.system,s=i.emitterShape;for(let n=0;n<i.behaviors.length;n++)i.behaviors[n]instanceof Ne&&(i.behaviors[n].subParticleSystem=t[i.behaviors[n].subParticleSystem])}})}parse(e,t){let r=super.parse(e,t);return this.linkReference(r),r}parseObject(e,t,r,i,s){let n;function l(d){return t[d]===void 0&&console.warn("THREE.ObjectLoader: Undefined geometry",d),t[d]}function a(d){if(d!==void 0){if(Array.isArray(d)){let p=[];for(let y=0,b=d.length;y<b;y++){let w=d[y];r[w]===void 0&&console.warn("THREE.ObjectLoader: Undefined material",w),p.push(r[w])}return p}return r[d]===void 0&&console.warn("THREE.ObjectLoader: Undefined material",d),r[d]}}function m(d){return i[d]===void 0&&console.warn("THREE.ObjectLoader: Undefined texture",d),i[d]}let h,u,f={textures:i,geometries:t,materials:r},c={};switch(e.type){case"QuarksPrefab":n=rr.fromJSON(e);break;case"ParticleEmitter":n=Ht.fromJSON(e.ps,f,c).emitter;break;case"Scene":n=new En,e.background!==void 0&&(Number.isInteger(e.background)?n.background=new Nn(e.background):n.background=m(e.background)),e.environment!==void 0&&(n.environment=m(e.environment)),e.fog!==void 0&&(e.fog.type==="Fog"?n.fog=new Fn(e.fog.color,e.fog.near,e.fog.far):e.fog.type==="FogExp2"&&(n.fog=new An(e.fog.color,e.fog.density)),e.fog.name!==""&&(n.fog.name=e.fog.name)),e.backgroundBlurriness!==void 0&&(n.backgroundBlurriness=e.backgroundBlurriness),e.backgroundIntensity!==void 0&&(n.backgroundIntensity=e.backgroundIntensity),e.backgroundRotation!==void 0&&n.backgroundRotation.fromArray(e.backgroundRotation),e.environmentIntensity!==void 0&&(n.environmentIntensity=e.environmentIntensity),e.environmentRotation!==void 0&&n.environmentRotation.fromArray(e.environmentRotation);break;case"PerspectiveCamera":n=new Gn(e.fov,e.aspect,e.near,e.far),e.focus!==void 0&&(n.focus=e.focus),e.zoom!==void 0&&(n.zoom=e.zoom),e.filmGauge!==void 0&&(n.filmGauge=e.filmGauge),e.filmOffset!==void 0&&(n.filmOffset=e.filmOffset),e.view!==void 0&&(n.view=Object.assign({},e.view));break;case"OrthographicCamera":n=new Cn(e.left,e.right,e.top,e.bottom,e.near,e.far),e.zoom!==void 0&&(n.zoom=e.zoom),e.view!==void 0&&(n.view=Object.assign({},e.view));break;case"AmbientLight":n=new Bn(e.color,e.intensity);break;case"DirectionalLight":n=new Rn(e.color,e.intensity);break;case"PointLight":n=new Un(e.color,e.intensity,e.distance,e.decay);break;case"RectAreaLight":n=new Jn(e.color,e.intensity,e.width,e.height);break;case"SpotLight":n=new Dn(e.color,e.intensity,e.distance,e.angle,e.penumbra,e.decay);break;case"HemisphereLight":n=new In(e.color,e.groundColor,e.intensity);break;case"LightProbe":n=new kn,e.sh!==void 0&&(n.sh=new Ln().fromArray(e.sh));break;case"SkinnedMesh":h=l(e.geometry),u=a(e.material),n=new qn(h,u),e.bindMode!==void 0&&(n.bindMode=e.bindMode),e.bindMatrix!==void 0&&n.bindMatrix.fromArray(e.bindMatrix),e.skeleton!==void 0&&(n.skeleton=e.skeleton);break;case"Mesh":h=l(e.geometry),u=a(e.material),n=new Qn(h,u);break;case"InstancedMesh":{h=l(e.geometry),u=a(e.material);let d=e.count,p=e.instanceMatrix,y=e.instanceColor;n=new Xn(h,u,d),n.instanceMatrix=new yi(new Float32Array(p.array),16),y!==void 0&&(n.instanceColor=new yi(new Float32Array(y.array),y.itemSize));break}case"BatchedMesh":h=l(e.geometry),u=a(e.material),n=new jn(e.maxGeometryCount,e.maxVertexCount,e.maxIndexCount,u),n.geometry=h,n.perObjectFrustumCulled=e.perObjectFrustumCulled,n.sortObjects=e.sortObjects,n._drawRanges=e.drawRanges,n._reservedRanges=e.reservedRanges,n._visibility=e.visibility,n._active=e.active,n._bounds=e.bounds.map(d=>{let p=new ts;p.min.fromArray(d.boxMin),p.max.fromArray(d.boxMax);let y=new es;return y.radius=d.sphereRadius,y.center.fromArray(d.sphereCenter),{boxInitialized:d.boxInitialized,box:p,sphereInitialized:d.sphereInitialized,sphere:y}}),n._maxGeometryCount=e.maxGeometryCount,n._maxVertexCount=e.maxVertexCount,n._maxIndexCount=e.maxIndexCount,n._geometryInitialized=e.geometryInitialized,n._geometryCount=e.geometryCount,n._matricesTexture=m(e.matricesTexture.uuid);break;case"LOD":n=new Hn;break;case"Line":n=new Yn(l(e.geometry),a(e.material));break;case"LineLoop":n=new Wn(l(e.geometry),a(e.material));break;case"LineSegments":n=new Zn(l(e.geometry),a(e.material));break;case"PointCloud":case"Points":n=new Kn(l(e.geometry),a(e.material));break;case"Sprite":n=new On(a(e.material));break;case"Group":n=new zn;break;case"Bone":n=new $n;break;default:n=new Pn}if(n.uuid=e.uuid,e.name!==void 0&&(n.name=e.name),e.matrix!==void 0?(n.matrix.fromArray(e.matrix),e.matrixAutoUpdate!==void 0&&(n.matrixAutoUpdate=e.matrixAutoUpdate),n.matrixAutoUpdate&&(n.matrix.decompose(n.position,n.quaternion,n.scale),isNaN(n.quaternion.x)&&n.quaternion.set(0,0,0,1))):(e.position!==void 0&&n.position.fromArray(e.position),e.rotation!==void 0&&n.rotation.fromArray(e.rotation),e.quaternion!==void 0&&n.quaternion.fromArray(e.quaternion),e.scale!==void 0&&n.scale.fromArray(e.scale)),e.up!==void 0&&n.up.fromArray(e.up),e.castShadow!==void 0&&(n.castShadow=e.castShadow),e.receiveShadow!==void 0&&(n.receiveShadow=e.receiveShadow),e.shadow&&(e.shadow.bias!==void 0&&(n.shadow.bias=e.shadow.bias),e.shadow.normalBias!==void 0&&(n.normalBias=e.shadow.normalBias),e.shadow.radius!==void 0&&(n.radius=e.shadow.radius),e.shadow.mapSize!==void 0&&n.mapSize.fromArray(e.shadow.mapSize),e.shadow.camera!==void 0&&(n.camera=this.parseObject(e.shadow.camera))),e.visible!==void 0&&(n.visible=e.visible),e.frustumCulled!==void 0&&(n.frustumCulled=e.frustumCulled),e.renderOrder!==void 0&&(n.renderOrder=e.renderOrder),e.userData!==void 0&&(n.userData=e.userData),e.layers!==void 0&&(n.layers.mask=e.layers),e.children!==void 0){let d=e.children;for(let p=0;p<d.length;p++)n.add(this.parseObject(d[p],t,r,i,s))}if(e.animations!==void 0){let d=e.animations;for(let p=0;p<d.length;p++){let y=d[p];n.animations.push(s[y])}}if(e.type==="LOD"){e.autoUpdate!==void 0&&(n.autoUpdate=e.autoUpdate);let d=e.levels;for(let p=0;p<d.length;p++){let y=d[p],b=n.getObjectByProperty("uuid",y.object);b!==void 0&&n.addLevel(b,y.distance)}}else e.type==="QuarksPrefab"&&n.resolveReferences(n);return n}};var bi=class o{static runOnAllParticleEmitters(e,t){e.traverse(r=>{r.type==="ParticleEmitter"&&t(r)}),e.type==="ParticleEmitter"&&t(e)}static addToBatchRenderer(e,t){o.runOnAllParticleEmitters(e,r=>{t.addSystem(r.system)})}static play(e){o.runOnAllParticleEmitters(e,t=>{t.system.play()})}static stop(e){o.runOnAllParticleEmitters(e,t=>{t.system.stop()})}static setAutoDestroy(e,t){o.runOnAllParticleEmitters(e,r=>{r.system.autoDestroy=t})}static endEmit(e){o.runOnAllParticleEmitters(e,t=>{t.system.endEmit()})}static restart(e){o.runOnAllParticleEmitters(e,t=>{t.system.restart()})}static pause(e){o.runOnAllParticleEmitters(e,t=>{t.system.pause()})}};Cr();ii(_r);console.log("%c Particle system powered by three.quarks. https://quarks.art/","font-size: 14px; font-weight: bold;");export{jr as ApplyCollision,bt as ApplyForce,$r as ApplySequences,Ie as AxisAngleGenerator,er as BaseBatchedRenderer,Yt as BaseSpriteBatch,Zt as BaseTrailBatch,Sf as BatchedParticleRenderer,tr as BatchedRenderer,ti as BehaviorFromJSON,Fe as BehaviorTypes,Ve as Bezier,St as ChangeEmitDirection,tt as CircleEmitter,_t as ColorBySpeed,Ue as ColorGeneratorFromJSON,lt as ColorOverLife,_e as ColorRange,et as ConeEmitter,Re as ConstantColor,T as ConstantValue,Rr as DEG2RAD,it as DonutEmitter,Ne as EmitSubParticleSystem,Zr as EmitterFromJSON,we as EmitterMode,ke as EmitterShapes,Ct as Euler,It as EulerGenerator,ut as ForceOverLife,ft as FrameOverLife,Pe as GeneratorFromJSON,ze as Gradient,gt as GravityForce,ot as GridEmitter,st as HemisphereEmitter,ce as IntervalValue,Pt as LimitSpeedOverLife,ae as MathUtils,se as Matrix3,Y as Matrix4,Ft as MeshSurfaceEmitter,_r as MeshSurfaceEmitterPlugin,Wr as NodeParticle,wt as Noise,pt as OrbitOverLife,Qt as ParticleEmitter,Kt as ParticleMeshPhysicsMaterial,Wt as ParticleMeshStandardMaterial,Ht as ParticleSystem,Je as PiecewiseBezier,Jt as PiecewiseFunction,ri as Plugins,nt as PointEmitter,xi as QuarksLoader,rr as QuarksPrefab,bi as QuarksUtil,V as Quaternion,Ur as RAD2DEG,Bt as RandomColor,Ut as RandomColorBetweenGradient,je as RandomQuatGenerator,pr as RecordState,at as RectangleEmitter,Ae as RenderMode,ht as Rotation3DOverLife,zt as RotationBySpeed,kt as RotationGeneratorFromJSON,mt as RotationOverLife,Kr as SequencerFromJSON,Ot as SizeBySpeed,ct as SizeOverLife,dt as SpeedOverLife,Te as SphereEmitter,$t as SpriteBatch,Dt as SpriteParticle,ki as SubParticleEmitMode,td as TRAIL_POINT_LAYOUT,wr as TRAIL_VERTEX_LAYOUT,Vt as TextureSequencer,jt as TrailBatch,Ee as TrailParticle,Mt as TurbulenceField,Le as VFXBatch,v as ValueGeneratorFromJSON,ue as Vector2,x as Vector3,xe as Vector3Function,Hr as Vector3GeneratorFromJSON,q as Vector4,At as WebGLCoordinateSystem,Lr as WebGPUCoordinateSystem,xt as WidthOverLength,Gi as ceilPowerOfTwo,re as clamp,wi as damp,Ni as degToRad,Ri as denormalize,Jr as euclideanModulo,Ci as floorPowerOfTwo,Si as generateUUID,Yi as getPhysicsResolver,Mr as getSpriteInstanceLayout,le as getValueFromEmitterMode,Mi as inverseLerp,Ai as isPowerOfTwo,Ir as lerp,ii as loadPlugin,vi as mapLinear,Ui as normalize,Vi as pingpong,Fi as radToDeg,Pi as randFloat,Ti as randFloatSpread,zi as randInt,Cr as registerShaderChunks,Ei as seededRandom,Bh as setPhysicsResolver,Bi as setQuaternionFromProperEuler,Oi as smootherstep,_i as smoothstep,ln as supportsFloat16Array,Ku as unloadPlugin};
