import React from 'react';
import {View,Text,TextInput,Pressable,Platform,useWindowDimensions} from 'react-native';
import {MaterialIcons} from '@expo/vector-icons';
import {LinearGradient} from 'expo-linear-gradient';
type Props={onAction?:(id:string)=>void,onInput?:(id:string,value:string)=>void};
const FONT_FAMILY={serif:Platform.select({web:'"Songti SC", serif',ios:'Songti SC',default:'serif'}),monospace:Platform.select({ios:'Menlo',default:'monospace'})};
export function G01Continue({onAction,onInput}:Props){return (<View testID="g01__root" style={{"flexDirection":"row","flexShrink":0,"paddingLeft":24,"paddingRight":24,"paddingTop":48,"paddingBottom":48,"backgroundColor":"#ffffff","alignItems":"center","justifyContent":"center","flexWrap":"nowrap","width":320,"height":160}}><Pressable testID="g01__continue" style={{"flexDirection":"row","width":"100%","height":64,"borderRadius":16,"backgroundColor":"#0040dc","alignItems":"center","justifyContent":"center","flexWrap":"nowrap"}} accessibilityRole="button" disabled={false} onPress={()=>onAction?.("continue")}><Text testID="g01__label" style={{"flexShrink":1,"fontSize":20,"lineHeight":24,"color":"#ffffff","textAlign":"center","fontWeight":"600"}}>{"Continue"}</Text></Pressable></View>);}
export default function GeneratedScreen({onAction,onInput}:Props){const {width,height}=useWindowDimensions();return <View testID="uniform-viewport" style={{width,height,backgroundColor:"#ffffff"}}><View testID={"g01"} style={{"width":320,"height":160,"flexShrink":0}}><G01Continue onAction={onAction} onInput={onInput}/></View></View>;}
