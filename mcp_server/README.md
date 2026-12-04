Prompt Engg
Context Engg
_ System Prompt
_ Tools Schema
_ Your Input Prompt
_ AIs Output
_ MCP Tools
_ Skills \* Memory
Harness Engg
Context Engg + Guardrails + Evals + Monitoring + Execution Env + Feedback & Improvement Loop

Loop Engg

Graph Engg (google adk multi agent system)

# MCP Server

    Build a Tool for each rest api endpoint

    REST API Endpoint #1:
    	Add new user
    		https://jsonplaceholder.typicode.com/users - POST

    	List all users
    		https://jsonplaceholder.typicode.com/users - GET

    	Get User details by id
    		https://jsonplaceholder.typicode.com/users/1 - GET

    	List all products
    		https://fakestoreapi.com/products - GET

    	Get Product Details by id
    		https://fakestoreapi.com/products/1 - GET



    # here comes the tool
    ### Tools
    # * tools are functions
    # * the functions must have name
    # * the function must have a description
    # * the function must return data
    # * the function can have arguments
    # * the desciption should not be same for any other tools
    # * tool must have a decorator @mcp.tool()
