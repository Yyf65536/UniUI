import React from 'react';
import { View, Image, Text } from 'react-native';

export default function CommonAssetComponent() {
  return <View style={{width:375,height:834,backgroundColor:'white'}}>
    <Text>Declared local asset smoke test</Text>
    <Image source={{uri:'https://uniui-assets.invalid/battery.png'}} resizeMode="stretch"
      style={{position:'absolute',left:8,top:228,width:175,height:131}} />
  </View>;
}
