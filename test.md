{
   "type": "function", 
   "function": 
   {
    "name": "get_current_temperature",      
    "description": "Get current temperature at a location.", 
    "parameters": 
        {
            "type": "object", 
            "properties": 
                {
                    "location": 
                        {
                            "type": "string", 
                            "description": "The location to get the temperature for, in the format \"City, State, Country\"."
                        }, 
                    "unit": 
                        {
                            "type": "string", 
                            "enum": ["celsius", "fahrenheit"], 
                            "description": "The unit to return the temperature in. Defaults to \"celsius\"."
                        }
                }, 
            "required": ["location"]
        }
    }
}
