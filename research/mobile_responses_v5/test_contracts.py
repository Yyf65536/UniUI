import json,unittest
from jsonschema import Draft202012Validator
from .schema import canonicalize,decode_text,prune_unused_definitions

class CanonicalContracts(unittest.TestCase):
    def test_invalid_fields_are_not_sanitized(self):
        schema={'type':'object','properties':{'text':{'type':'string'},'size':{'type':'number'}},'required':['text'],'additionalProperties':False}
        for value in ({'text':'Keep','fontSize':None},{'type':'object','text':'Keep'},{'size':12},{'text':None}):
            self.assertEqual(canonicalize(value,schema),value)
            self.assertFalse(Draft202012Validator(schema).is_valid(value))
        self.assertEqual(canonicalize({'text':'Keep','size':None},schema),{'text':'Keep'})
        self.assertEqual(decode_text('{"text":',schema),'{"text":')

    def test_reachable_recursive_constraints_stay_exact(self):
        schema={'type':'object','properties':{'node':{'$ref':'#/$defs/node'}},'required':['node'],'additionalProperties':False,'$defs':{'unused':{'type':'string'},'node':{'anyOf':[{'type':'null'},{'type':'object','properties':{'next':{'$ref':'#/$defs/node'}},'required':['next'],'additionalProperties':False}]}}}
        pruned=prune_unused_definitions(schema)
        self.assertEqual(set(pruned['$defs']),{'node'})
        self.assertEqual(pruned['$defs']['node'],schema['$defs']['node'])
        for value in ({'node':None},{'node':{'next':None}},{'node':{'next':0}},{'node':{'extra':None}}):
            self.assertEqual(Draft202012Validator(schema).is_valid(value),Draft202012Validator(pruned).is_valid(value))

if __name__=='__main__':unittest.main()
